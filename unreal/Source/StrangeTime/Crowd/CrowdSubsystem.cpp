#include "CrowdSubsystem.h"

#include "CrowdMass.h"
#include "CrowdPed.h"
#include "../Player/StrangeTimeGameMode.h"
#include "../StrangeTime.h"
#include "../UI/MapData.h"
#include "../World/SkyCycle.h"

#include "Algo/BinarySearch.h"
#include "EngineUtils.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "MassCommonFragments.h"
#include "MassEntityManager.h"
#include "MassLODCollectorProcessor.h"
#include "MassLODTrait.h"
#include "MassMovableVisualizationTrait.h"
#include "MassRepresentationActorManagement.h"
#include "MassRepresentationFragments.h"
#include "MassRepresentationProcessor.h"
#include "MassVisualizationLODProcessor.h"
#include "MassSpawnerSubsystem.h"
#include "Camera/PlayerCameraManager.h"

static TAutoConsoleVariable<int32> CVarCrowd(TEXT("st.Crowd"), -1,
	TEXT("Pavement crowd: -1 on in the game only, 0 off, n that many people (max)."));

static TAutoConsoleVariable<float> CVarFillMax(TEXT("st.CrowdFillMax"), 14000.f,
	TEXT("How far out (cm) the first fill of the crowd goes. Small (2500) packs everyone close, for a shot."));

// Full bodies (the skinned mannequin) are what people cost the render thread; past these they're a cylinder.
static TAutoConsoleVariable<int32> CVarBodies(TEXT("st.CrowdBodies"), 40, TEXT("Most full mannequins at once. Read when the crowd starts."));
static TAutoConsoleVariable<float> CVarBodyRange(TEXT("st.CrowdBodyRange"), 2500.f, TEXT("How near (cm) the camera a full mannequin is used. Read when the crowd starts."));

static constexpr float PaveHalfCm = 100.f;     // build_area.py: pavements are 2 m wide
static constexpr float FillMin = 800.f, SpawnMin = 9000.f, SpawnMax = 14000.f, DespawnRange = 17000.f;

FVector2f FCrowdPath::At(float S, FVector2f& Dir, float Lat) const
{
	int32 i = Algo::UpperBound(Cum, S) - 1;
	i = FMath::Clamp(i, 0, Pts.Num() - 2);
	const FVector2f D = Pts[i + 1] - Pts[i];
	const float L = D.Size();
	Dir = L > UE_SMALL_NUMBER ? D / L : FVector2f(1.f, 0.f);
	const float T = L > UE_SMALL_NUMBER ? FMath::Clamp((S - Cum[i]) / L, 0.f, 1.f) : 0.f;
	return Pts[i] + Dir * (L * T) + FMath::Lerp(Out[i], Out[i + 1], T) * Lat;
}

bool UCrowdSubsystem::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}

TStatId UCrowdSubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UCrowdSubsystem, STATGROUP_Tickables);
}

void UCrowdSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Collection.InitializeDependency<UMassSpawnerSubsystem>();
	// The three processors that sort people by distance and draw them are off until asked for (Epic's crowd sample
	// has its own subclasses); nothing else in the game uses Mass, so on for everyone is fine.
	GetMutableDefault<UMassLODCollectorProcessor>()->SetShouldAutoRegisterWithGlobalList(true);
	GetMutableDefault<UMassVisualizationLODProcessor>()->SetShouldAutoRegisterWithGlobalList(true);
	GetMutableDefault<UMassVisualizationProcessor>()->SetShouldAutoRegisterWithGlobalList(true);
	Super::Initialize(Collection);
}

bool UCrowdSubsystem::IsWanted()
{
	if (Mode == -2)
	{
		int32 N = CVarCrowd.GetValueOnGameThread();
		int32 FromCommandLine = 0;
		if (FParse::Value(FCommandLine::Get(), TEXT("Crowd="), FromCommandLine))
		{
			N = FromCommandLine;
		}
		if (N < 0)
		{
			N = GetWorld()->GetAuthGameMode<AStrangeTimeGameMode>() ? MaxAgents : 0;
		}
		MaxAgents = N;
		Mode = N > 0 ? 1 : 0;
	}
	// The cvar can still be changed in play.
	const int32 Cv = CVarCrowd.GetValueOnGameThread();
	if (Cv >= 0 && Cv != MaxAgents)
	{
		MaxAgents = Cv;
		Mode = Cv > 0 ? 1 : 0;
	}
	return Mode == 1;
}

void UCrowdSubsystem::BuildPaths(const FMapData& Data)
{
	Paths.Reset();
	Samples.Reset();
	for (const FMapRoad& R : Data.Roads)
	{
		if (R.Points.Num() < 2)
		{
			continue;
		}
		float Weight = 0.5f;
		if (R.Name.Contains(TEXT("Albert Road")) || R.Name.Contains(TEXT("Commercial Road"))) Weight = 4.f;
		else if (R.Type == TEXT("primary"))      Weight = 2.5f;
		else if (R.Type == TEXT("secondary"))    Weight = 2.f;
		else if (R.Type == TEXT("tertiary"))     Weight = 1.5f;
		else if (R.Type == TEXT("residential"))  Weight = 1.f;
		else if (R.Type == TEXT("unclassified")) Weight = 0.7f;
		else if (R.Type == TEXT("service"))      Weight = 0.15f;

		const float Off = R.WidthCm * 0.5f + PaveHalfCm;
		for (int32 Side = -1; Side <= 1; Side += 2)
		{
			FCrowdPath P;
			const int32 N = R.Points.Num();
			for (int32 i = 0; i < N; ++i)
			{
				// The mitre of the two edges' normals, clamped so a hairpin doesn't throw it far.
				FVector2f Na = FVector2f::ZeroVector, Nb = FVector2f::ZeroVector;
				if (i > 0)
				{
					const FVector2f D = (R.Points[i] - R.Points[i - 1]).GetSafeNormal();
					Na = FVector2f(-D.Y, D.X);
				}
				if (i < N - 1)
				{
					const FVector2f D = (R.Points[i + 1] - R.Points[i]).GetSafeNormal();
					Nb = FVector2f(-D.Y, D.X);
				}
				FVector2f Nm = (Na + Nb).GetSafeNormal();
				const float Ref = i > 0 ? FVector2f::DotProduct(Nm, Na) : FVector2f::DotProduct(Nm, Nb);
				const FVector2f Away = Nm * (Side / FMath::Max(0.5f, Ref));
				const FVector2f Pt = R.Points[i] + Away * Off;
				if (P.Pts.Num() == 0 || FVector2f::Distance(P.Pts.Last(), Pt) > 1.f)
				{
					P.Cum.Add(P.Pts.Num() ? P.Cum.Last() + FVector2f::Distance(P.Pts.Last(), Pt) : 0.f);
					P.Pts.Add(Pt);
					P.Out.Add(Away);
				}
			}
			if (P.Pts.Num() < 2 || P.Cum.Last() < 400.f)
			{
				continue;
			}
			P.Length = P.Cum.Last();
			const int32 Index = Paths.Num();
			const int32 Steps = FMath::FloorToInt(P.Length / 400.f);
			for (int32 s = 0; s <= Steps; ++s)
			{
				FVector2f Dir;
				const float S = FMath::Min(P.Length, s * 400.f);
				Samples.Add({P.At(S, Dir), Index, S, Weight});
			}
			Paths.Add(MoveTemp(P));
		}
	}
	UE_LOG(LogStrangeTime, Display, TEXT("Crowd: %d pavement paths, %d spots"), Paths.Num(), Samples.Num());
}

void UCrowdSubsystem::BuildConfig()
{
	Config.AddTrait(*NewObject<UCrowdWalkerTrait>(this));

	Config.AddTrait(*NewObject<UMassLODCollectorTrait>(this));   // who's near: the viewers are the player controllers
	UMassMovableVisualizationTrait* Vis = NewObject<UMassMovableVisualizationTrait>(this);
	// Far out: a person-sized cylinder, a dark coat over darker legs (M_CrowdFar, Python/make_crowd_material.py).
	FMassStaticMeshInstanceVisualizationMeshDesc Far;
	Far.Mesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	Far.LocalTransform = FTransform(FRotator::ZeroRotator, FVector(0, 0, 85), FVector(0.4, 0.4, 1.7));
	if (UMaterialInterface* Coat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/World/M_CrowdFar")))
	{
		Far.MaterialOverrides.Add(Coat);
	}
	Far.ISMComponentClass = UCrowdFarBodies::StaticClass();
	Vis->StaticMeshInstanceDesc.Meshes.Add(Far);
	Vis->HighResTemplateActor = ACrowdPed::StaticClass();
	Vis->Params.RepresentationActorManagementClass = UMassRepresentationActorManagement::StaticClass();
	Vis->Params.LODRepresentation[EMassLOD::High] = EMassRepresentationType::HighResSpawnedActor;
	Vis->Params.LODRepresentation[EMassLOD::Medium] = EMassRepresentationType::StaticMeshInstance;
	Vis->Params.LODRepresentation[EMassLOD::Low] = EMassRepresentationType::StaticMeshInstance;
	Vis->Params.LODRepresentation[EMassLOD::Off] = EMassRepresentationType::None;
	const float Base[EMassLOD::Max] = {0.f, CVarBodyRange.GetValueOnGameThread(), 8000.f, 14000.f};
	const int32 Count[EMassLOD::Max] = {CVarBodies.GetValueOnGameThread(), 200, 400, MAX_int32};
	for (int32 i = 0; i < EMassLOD::Max; ++i)
	{
		Vis->LODParams.BaseLODDistance[i] = Base[i];
		Vis->LODParams.VisibleLODDistance[i] = Base[i] * 1.5f;
		Vis->LODParams.LODMaxCount[i] = Count[i];
	}
	Config.AddTrait(*Vis);
}

float UCrowdSubsystem::Density() const
{
	const USkyCycle* Sky = GetWorld()->GetSubsystem<USkyCycle>();
	if (!Sky)
	{
		return 1.f;
	}
	// Share of MaxAgents out and about by the hour: dead at 3 am, rush at 8 and 5.
	static const float Hours[] = {0, 3, 6, 8, 12, 17, 20, 23, 24};
	static const float Share[] = {0.25f, 0.08f, 0.3f, 0.9f, 1.f, 1.f, 0.65f, 0.35f, 0.25f};
	const float H = FMath::Fmod(Sky->Minutes / 60.f, 24.f);
	float D = 1.f;
	for (int32 i = 0; i < 8; ++i)
	{
		if (H <= Hours[i + 1])
		{
			D = FMath::Lerp(Share[i], Share[i + 1], (H - Hours[i]) / (Hours[i + 1] - Hours[i]));
			break;
		}
	}
	return D * (1.f - 0.6f * FMath::Clamp(Sky->Rain, 0.f, 1.f));
}

void UCrowdSubsystem::GetPeople(TArray<FVector3f>& Out) const
{
	const UMassSpawnerSubsystem* Spawner = GetWorld()->GetSubsystem<UMassSpawnerSubsystem>();
	if (!Spawner || !Agents.Num())
	{
		return;
	}
	const FMassEntityManager& EM = const_cast<UMassSpawnerSubsystem*>(Spawner)->GetEntityManagerChecked();
	for (const FMassEntityHandle& E : Agents)
	{
		if (const FTransformFragment* T = EM.IsEntityValid(E) && EM.IsEntityBuilt(E) ? EM.GetFragmentDataPtr<FTransformFragment>(E) : nullptr)
		{
			const FVector L = T->GetTransform().GetTranslation();
			Out.Emplace(L.X, L.Y, 40.f);
		}
	}
}

void UCrowdSubsystem::Cull(const FVector2f& Origin, int32 Want)
{
	UMassSpawnerSubsystem* Spawner = GetWorld()->GetSubsystem<UMassSpawnerSubsystem>();
	FMassEntityManager& EM = Spawner->GetEntityManagerChecked();
	TArray<FMassEntityHandle> Kill;
	for (int32 i = Agents.Num() - 1; i >= 0; --i)
	{
		const FTransformFragment* T = EM.IsEntityValid(Agents[i]) && EM.IsEntityBuilt(Agents[i]) ? EM.GetFragmentDataPtr<FTransformFragment>(Agents[i]) : nullptr;
		if (!T)
		{
			Agents.RemoveAtSwap(i);
			continue;
		}
		const FVector L = T->GetTransform().GetTranslation();
		if (Agents.Num() > Want || FVector2f::Distance(FVector2f(L.X, L.Y), Origin) > DespawnRange)
		{
			Kill.Add(Agents[i]);
			Agents.RemoveAtSwap(i);
		}
	}
	if (Kill.Num())
	{
		Spawner->DestroyEntities(Kill);
	}
}

void UCrowdSubsystem::Fill(const FVector2f& Origin, int32 Want)
{
	const int32 Need = FMath::Min(Want - Agents.Num(), 40);
	if (Need <= 0)
	{
		return;
	}
	// First fill anywhere around; after that, new people appear out where nobody's looking.
	const float Lo = Agents.Num() < Want / 2 ? FillMin : SpawnMin;
	TArray<int32> Near;
	TArray<float> Acc;
	float Total = 0.f;
	for (int32 i = 0; i < Samples.Num(); ++i)
	{
		const float D = FVector2f::Distance(Samples[i].P, Origin);
		if (D >= Lo && D <= (Lo == FillMin ? CVarFillMax.GetValueOnGameThread() : SpawnMax))
		{
			Total += Samples[i].Weight;
			Near.Add(i);
			Acc.Add(Total);
		}
	}
	if (!Near.Num())
	{
		return;
	}

	UMassSpawnerSubsystem* Spawner = GetWorld()->GetSubsystem<UMassSpawnerSubsystem>();
	const FMassEntityTemplate& Template = Config.GetOrCreateEntityTemplate(*GetWorld());
	TArray<FMassEntityHandle> Made;
	{
		TSharedPtr<FMassEntityManager::FEntityCreationContext> Ctx = Spawner->SpawnEntities(Template, Need, Made);
		FMassEntityManager& EM = Spawner->GetEntityManagerChecked();
		for (const FMassEntityHandle& E : Made)
		{
			const int32 K = Algo::LowerBound(Acc, Rng.FRand() * Total);
			const FCrowdSample& S = Samples[Near[FMath::Min(K, Near.Num() - 1)]];
			FCrowdWalkFragment& W = EM.GetFragmentDataChecked<FCrowdWalkFragment>(E);
			W.Path = S.Path;
			W.S = S.S;
			W.Dir = Rng.FRand() < 0.5f ? 1 : -1;
			W.Speed = 105.f + 50.f * Rng.FRand();
			W.Jitter = Rng.FRand();
			W.Lat = W.Lane();
			FVector2f Along;
			const FVector2f P = Paths[S.Path].At(S.S, Along, W.Lat);
			EM.GetFragmentDataChecked<FTransformFragment>(E).GetMutableTransform().SetTranslation(FVector(P.X, P.Y, GroundZ));
		}
	}
	Agents.Append(Made);
}

void UCrowdSubsystem::Tick(float DeltaSeconds)
{
	if (!IsWanted())
	{
		if (Agents.Num())
		{
			Cull(FVector2f::ZeroVector, 0);
		}
		return;
	}
	Accum += DeltaSeconds;
	if (Accum < 0.4f)
	{
		return;
	}
	Accum = 0.f;

	APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (!PC)
	{
		return;
	}
	if (!bBuilt)
	{
		TSharedPtr<const FMapData> Data = FMapData::Get(FMapData::AreaForMap(GetWorld()->GetMapName()));
		if (!Data)
		{
			Mode = 0;
			return;
		}
		BuildPaths(*Data);
		BuildConfig();
		bBuilt = true;
	}
	// Round the camera, not the pawn: a bench's -View moves only the camera.
	const FVector Where = PC->PlayerCameraManager->GetCameraLocation();
	const FVector2f Origin(Where.X, Where.Y);
	const int32 Want = FMath::RoundToInt(MaxAgents * Density());
	Cull(Origin, Want);
	Fill(Origin, Want);
	if (GetWorld()->GetTimeSeconds() >= NextLog)
	{
		NextLog = GetWorld()->GetTimeSeconds() + 5.0;
		int32 Close = 0;
		for (TActorIterator<ACrowdPed> It(GetWorld()); It; ++It)
		{
			Close += !It->IsHidden();
		}
		int32 Lod[EMassLOD::Max + 1] = {}, Rep[8] = {};
		FMassEntityManager& EM = GetWorld()->GetSubsystem<UMassSpawnerSubsystem>()->GetEntityManagerChecked();
		for (const FMassEntityHandle& A : Agents)
		{
			if (const FMassRepresentationLODFragment* L = EM.GetFragmentDataPtr<FMassRepresentationLODFragment>(A))
			{
				++Lod[FMath::Clamp<int32>(L->LOD, 0, EMassLOD::Max)];
			}
			if (const FMassRepresentationFragment* R = EM.GetFragmentDataPtr<FMassRepresentationFragment>(A))
			{
				++Rep[FMath::Clamp<int32>((int32)R->CurrentRepresentation, 0, 7)];
			}
		}
		UE_LOG(LogStrangeTime, Display, TEXT("Crowd: %d of %d (density %.2f), %d paths, %d mannequin actors; LOD high/med/low/off %d/%d/%d/%d; shown as actor %d, low-res actor %d, mesh %d, none %d"),
			Agents.Num(), Want, Density(), Paths.Num(), Close, Lod[0], Lod[1], Lod[2], Lod[3],
			Rep[(int32)EMassRepresentationType::HighResSpawnedActor], Rep[(int32)EMassRepresentationType::LowResSpawnedActor],
			Rep[(int32)EMassRepresentationType::StaticMeshInstance], Rep[(int32)EMassRepresentationType::None]);
	}
}
