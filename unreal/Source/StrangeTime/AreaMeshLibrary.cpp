#include "AreaMeshLibrary.h"

#include "StrangeTime.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "DistanceFieldAtlas.h"
#include "Dom/JsonObject.h"
#include "GameFramework/Actor.h"
#include "Engine/StaticMesh.h"
#include "PhysicsEngine/BodySetup.h"
#include "Materials/MaterialInterface.h"
#include "MeshCardBuild.h"
#include "MeshCardRepresentation.h"
#include "MeshDescription.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "StaticMeshAttributes.h"
#include "UObject/Package.h"

#if WITH_EDITOR
#include "AssetRegistry/AssetRegistryModule.h"
#endif

TArray<UStaticMesh*> UAreaMeshLibrary::BuildAreaMeshes(const FString& JsonPath, const FString& PackageFolder,
	const FString& MaterialFolder)
{
	TArray<UStaticMesh*> Meshes;
#if WITH_EDITOR
	FString Text;
	TSharedPtr<FJsonObject> Root;
	if (!FFileHelper::LoadFileToString(Text, *JsonPath)
		|| !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) || !Root.IsValid())
	{
		UE_LOG(LogStrangeTime, Error, TEXT("Area: couldn't read %s"), *JsonPath);
		return Meshes;
	}

	for (const TSharedPtr<FJsonValue>& CellValue : Root->GetArrayField(TEXT("cells")))
	{
		const TSharedPtr<FJsonObject> Cell = CellValue->AsObject();
		const FString Name = Cell->GetStringField(TEXT("name"));

		FMeshDescription Desc;
		FStaticMeshAttributes Attributes(Desc);
		Attributes.Register();
		TVertexAttributesRef<FVector3f> Positions = Attributes.GetVertexPositions();
		TVertexInstanceAttributesRef<FVector3f> Normals = Attributes.GetVertexInstanceNormals();
		TVertexInstanceAttributesRef<FVector2f> UVs = Attributes.GetVertexInstanceUVs();
		TPolygonGroupAttributesRef<FName> SlotNames = Attributes.GetPolygonGroupMaterialSlotNames();

		// Weld by position, so Nanite sees one connected surface; normals and UVs stay per corner.
		TMap<FVector3f, FVertexID> Welded;
		TArray<FStaticMaterial> Materials;

		for (const TSharedPtr<FJsonValue>& SectionValue : Cell->GetArrayField(TEXT("sections")))
		{
			const TSharedPtr<FJsonObject> Section = SectionValue->AsObject();
			const FString Mat = Section->GetStringField(TEXT("mat"));
			const TArray<TSharedPtr<FJsonValue>>& Pos = Section->GetArrayField(TEXT("pos"));
			const TArray<TSharedPtr<FJsonValue>>& Nrm = Section->GetArrayField(TEXT("nrm"));
			const TArray<TSharedPtr<FJsonValue>>& Uv = Section->GetArrayField(TEXT("uv"));
			const TArray<TSharedPtr<FJsonValue>>& Idx = Section->GetArrayField(TEXT("idx"));

			const FPolygonGroupID Group = Desc.CreatePolygonGroup();
			SlotNames[Group] = FName(*Mat);
			// MI_<mat> (a real surface, e.g. Megascans) if there is one, else the flat stand-in M_<mat>.
			UMaterialInterface* Material = LoadObject<UMaterialInterface>(nullptr,
				*(MaterialFolder / (TEXT("MI_") + Mat)), nullptr, LOAD_NoWarn);
			if (!Material)
			{
				Material = LoadObject<UMaterialInterface>(nullptr, *(MaterialFolder / (TEXT("M_") + Mat)), nullptr, LOAD_NoWarn);
			}
			if (!Material)
			{
				UE_LOG(LogStrangeTime, Warning, TEXT("Area: no material M_%s in %s"), *Mat, *MaterialFolder);
			}
			Materials.Add(FStaticMaterial(Material, FName(*Mat), FName(*Mat)));

			const int32 NumVerts = Pos.Num() / 3;
			TArray<FVertexInstanceID> Corners;
			TArray<FVector3f> CornerPos;
			Corners.SetNum(NumVerts);
			CornerPos.SetNum(NumVerts);
			for (int32 i = 0; i < NumVerts; ++i)
			{
				const FVector3f P(Pos[3 * i]->AsNumber(), Pos[3 * i + 1]->AsNumber(), Pos[3 * i + 2]->AsNumber());
				FVertexID* Found = Welded.Find(P);
				const FVertexID Vertex = Found ? *Found : Welded.Add(P, Desc.CreateVertex());
				Positions[Vertex] = P;
				const FVertexInstanceID Corner = Desc.CreateVertexInstance(Vertex);
				Normals[Corner] = FVector3f(Nrm[3 * i]->AsNumber(), Nrm[3 * i + 1]->AsNumber(), Nrm[3 * i + 2]->AsNumber());
				UVs.Set(Corner, 0, FVector2f(Uv[2 * i]->AsNumber(), Uv[2 * i + 1]->AsNumber()));
				Corners[i] = Corner;
				CornerPos[i] = P;
			}

			// The Python side doesn't care about winding: turn each triangle to face its normal.
			// Unreal's front face has the normal (C - A) x (B - A) (see MeshDescription.cpp).
			for (int32 t = 0; t + 2 < Idx.Num(); t += 3)
			{
				int32 A = static_cast<int32>(Idx[t]->AsNumber());
				int32 B = static_cast<int32>(Idx[t + 1]->AsNumber());
				int32 C = static_cast<int32>(Idx[t + 2]->AsNumber());
				const FVector3f Face = FVector3f::CrossProduct(CornerPos[C] - CornerPos[A], CornerPos[B] - CornerPos[A]);
				if (Face.SizeSquared() < 1e-6f)
				{
					continue;
				}
				if (FVector3f::DotProduct(Face, Normals[Corners[A]]) < 0.f)
				{
					Swap(B, C);
				}
				Desc.CreateTriangle(Group, {Corners[A], Corners[B], Corners[C]});
			}
		}

		UPackage* Package = CreatePackage(*(PackageFolder / Name));
		// A rebuild: the old mesh (deleted by the caller) can still be in memory under this name.
		if (UStaticMesh* Old = FindObject<UStaticMesh>(Package, *Name))
		{
			Old->ClearFlags(RF_Public | RF_Standalone);
			Old->Rename(nullptr, GetTransientPackage(), REN_DontCreateRedirectors | REN_NonTransactional);
		}
		UStaticMesh* Mesh = NewObject<UStaticMesh>(Package, FName(*Name), RF_Public | RF_Standalone);
		Mesh->SetStaticMaterials(Materials);
		FStaticMeshSourceModel& Source = Mesh->AddSourceModel();
		Source.BuildSettings.bRecomputeNormals = false;
		Source.BuildSettings.bRecomputeTangents = true;
		Source.BuildSettings.bGenerateLightmapUVs = false;     // Lumen: no lightmaps
		Mesh->CreateMeshDescription(0, MoveTemp(Desc));
		Mesh->CommitMeshDescription(0);
		// An importer does this for you. Without it the mesh draws, but its distance field is quietly
		// built from no triangles at all: Lumen then lights the street as if the buildings weren't there.
		for (int32 i = 0; i < Materials.Num(); ++i)
		{
			Mesh->GetSectionInfoMap().Set(0, i, FMeshSectionInfo(i));
		}
		Mesh->GetOriginalSectionInfoMap().CopyFrom(Mesh->GetSectionInfoMap());
		FMeshNaniteSettings Nanite = Mesh->GetNaniteSettings();
		Nanite.bEnabled = true;
		Mesh->SetNaniteSettings(Nanite);
		// Collide with the triangles themselves, so people can walk the pavements and into kerbs.
		Mesh->CreateBodySetup();
		Mesh->GetBodySetup()->CollisionTraceFlag = CTF_UseComplexAsSimple;
		Mesh->Build(true);
		Mesh->PostEditChange();
		Mesh->MarkPackageDirty();
		FAssetRegistryModule::AssetCreated(Mesh);
		Meshes.Add(Mesh);
	}
	// Their distance fields and Lumen cards are made in the background, and thrown away if the editor quits first.
	if (GDistanceFieldAsyncQueue && GCardRepresentationAsyncQueue)
	{
		GDistanceFieldAsyncQueue->BlockUntilAllBuildsComplete();
		GCardRepresentationAsyncQueue->BlockUntilAllBuildsComplete();
	}
	UE_LOG(LogStrangeTime, Display, TEXT("Area: built %d meshes from %s"), Meshes.Num(), *JsonPath);
#endif
	return Meshes;
}

int32 UAreaMeshLibrary::AddKitInstances(AActor* Owner, const FString& JsonPath, const FString& MeshFolder)
{
	FString Text;
	TSharedPtr<FJsonObject> Root;
	if (!Owner || !Owner->GetRootComponent() || !FFileHelper::LoadFileToString(Text, *JsonPath)
		|| !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) || !Root.IsValid())
	{
		UE_LOG(LogStrangeTime, Error, TEXT("Area: can't add kit instances from %s"), *JsonPath);
		return 0;
	}

	TMap<FString, TArray<FTransform>> ByPart;
	for (const TSharedPtr<FJsonValue>& Value : Root->GetArrayField(TEXT("instances")))
	{
		const TSharedPtr<FJsonObject> Inst = Value->AsObject();
		const TArray<TSharedPtr<FJsonValue>>& T = Inst->GetArrayField(TEXT("t"));
		ByPart.FindOrAdd(Inst->GetStringField(TEXT("part"))).Add(FTransform(
			FRotator(0.0, T[3]->AsNumber(), 0.0),
			FVector(T[0]->AsNumber(), T[1]->AsNumber(), T[2]->AsNumber()),
			FVector(T[4]->AsNumber(), 1.0, T.Num() > 5 ? T[5]->AsNumber() : 1.0)));   // [x, y, z, yaw, sx, (sz)]
	}

	int32 Added = 0;
	for (const TPair<FString, TArray<FTransform>>& Part : ByPart)
	{
		// A part is Kit_<part> in MeshFolder, or, starting with /, a mesh of its own (e.g. a Megascans kerb),
		// which can end __<slot>=<material> to put a material from MeshFolder's sibling Materials in a slot
		// (a Fab car's paint).
		const bool bPath = Part.Key.StartsWith(TEXT("/"));
		FString MeshPath = bPath ? Part.Key : MeshFolder / (TEXT("Kit_") + Part.Key);
		FString Slot, MaterialName;
		if (bPath && MeshPath.Contains(TEXT("=")))
		{
			FString Override;
			MeshPath.Split(TEXT("__"), &MeshPath, &Override, ESearchCase::CaseSensitive, ESearchDir::FromEnd);
			Override.Split(TEXT("="), &Slot, &MaterialName);
		}
		UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, *MeshPath);
		if (!Mesh)
		{
			UE_LOG(LogStrangeTime, Warning, TEXT("Area: no kit mesh %s"), *MeshPath);
			continue;
		}
		UInstancedStaticMeshComponent* Component = NewObject<UInstancedStaticMeshComponent>(Owner,
			MakeUniqueObjectName(Owner, UInstancedStaticMeshComponent::StaticClass(),
				FName(*(FPaths::GetBaseFilename(MeshPath) + (MaterialName.IsEmpty() ? TEXT("") : TEXT("_") + MaterialName)))),
			RF_Transactional);
		Component->SetStaticMesh(Mesh);
		// Kit has no collision except what you can walk or drive into (garden walls, piers, railings,
		// hedges): a physics body per instance, ~3000 a streaming cell, is created on the game thread as
		// the cell loads, and was the driving hitch. Windows, doors, bins and so on aren't solid anyway.
		static const TCHAR* Solid[] = {TEXT("st_wall"), TEXT("st_pier"), TEXT("st_coping"), TEXT("st_railing"), TEXT("st_hedge")};
		// Not the Megascans kerb stones: their bodies were 27-31% of the extra time in slow drive frames, and the solid pavement mesh under them has its own kerb face.
		bool bSolid = bPath && !Part.Key.Contains(TEXT("Street_Curbs"));
		for (const TCHAR* Prefix : Solid)
		{
			bSolid = bSolid || Part.Key.StartsWith(Prefix);
		}
		if (!bSolid)
		{
			Component->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		}
		if (!MaterialName.IsEmpty())
		{
			// A Fab car: hundreds of them, each many materials, would keep Lumen capturing their cards
			// (a millisecond a frame); they're lit the same without adding to the bounce.
			Component->bAffectDynamicIndirectLighting = false;
			const FString MaterialPath = FPaths::GetPath(MeshFolder) / TEXT("Materials") / MaterialName;
			if (UMaterialInterface* Material = LoadObject<UMaterialInterface>(nullptr, *MaterialPath))
			{
				Component->SetMaterialByName(FName(*Slot), Material);
			}
			else
			{
				UE_LOG(LogStrangeTime, Warning, TEXT("Area: no material %s"), *MaterialPath);
			}
		}
		Component->SetupAttachment(Owner->GetRootComponent());
		Owner->AddInstanceComponent(Component);
		Component->RegisterComponent();
		Component->AddInstances(Part.Value, false, true);
		Added += Part.Value.Num();
	}
	UE_LOG(LogStrangeTime, Display, TEXT("Area: %d kit instances of %d parts"), Added, ByPart.Num());
	return Added;
}
