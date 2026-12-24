#include "TrafficSubsystem.h"

#include "../Crowd/CrowdSubsystem.h"
#include "../Player/StrangeTimeGameMode.h"
#include "../StrangeTime.h"
#include "../UI/MapData.h"

#include "Algo/BinarySearch.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/BoxComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"

static TAutoConsoleVariable<int32> CVarTraffic(TEXT("st.Traffic"), -1,
	TEXT("Moving cars: -1 on in the game only, 0 off, n that many (max)."));

namespace
{
/** The parked cars' four bodies, in EStrangeBody order, at about the parked mix (build_area.py FAB_CARS). */
struct FTrafficBody { const TCHAR* Mesh; const TCHAR* PaintSlot; float Lift; float Share; };
const FTrafficBody BodyTypes[] = {
	{TEXT("Hatchback"), TEXT("M_Hatchback_BODY"), -0.4f, 0.60f},
	{TEXT("SportsCar"), TEXT("Mi_SportsCar_Body"), 1.9f, 0.05f},
	{TEXT("SUV"), TEXT("M_Main"), -3.f, 0.25f},
	{TEXT("Pickup"), TEXT("Pickup_Body"), 0.f, 0.10f},
};
constexpr int32 CarPaints = 8, CarBoxes = 8;
constexpr float CarSpawnMin = 6000.f, CarSpawnMax = 35000.f, CarDespawnRange = 42000.f, CarFirstMin = 1500.f;
/** Past this a car turning up or going is a few pixels. */
constexpr float CarFarSight = 25000.f;

FVector2f FlatOf(const FVector& V)
{
	return FVector2f(V.X, V.Y);
}
}

bool UTrafficSubsystem::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}

TStatId UTrafficSubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UTrafficSubsystem, STATGROUP_Tickables);
}

bool UTrafficSubsystem::IsWanted()
{
	if (Mode == -2)
	{
		int32 N = CVarTraffic.GetValueOnGameThread();
		FParse::Value(FCommandLine::Get(), TEXT("Traffic="), N);
		if (N < 0)
		{
			N = GetWorld()->GetAuthGameMode<AStrangeTimeGameMode>() ? MaxCars : 0;
		}
		MaxCars = N;
		Mode = N > 0 ? 1 : 0;
	}
	const int32 Cv = CVarTraffic.GetValueOnGameThread();
	if (Cv >= 0 && Cv != MaxCars)
	{
		MaxCars = Cv;
		Mode = Cv > 0 ? 1 : 0;
	}
	return Mode == 1;
}

bool UTrafficSubsystem::Start()
{
	const TSharedPtr<const FLaneData> Lanes = FLaneData::Get(FMapData::AreaForMap(GetWorld()->GetMapName()));
	if (!Lanes)
	{
		return false;
	}
	Sim.Init(Lanes);
	float RoadCm = 0.f;
	for (int32 i = 0; i < Lanes->Lanes.Num(); ++i)
	{
		const FMapLane& L = Lanes->Lanes[i];
		RoadCm += L.Length();
		if (L.Turn == ELaneTurn::None && L.Length() >= 1200.f)
		{
			Starts.Emplace(i, L.PointAt(L.Length() / 2.f));
		}
	}
	Room = int32(RoadCm / 5000.f);      // one car per 50 m of lane: Albert Road has 1.9 km of it

	Holder = GetWorld()->SpawnActor<AActor>();
	USceneComponent* Root = NewObject<USceneComponent>(Holder);
	Holder->SetRootComponent(Root);
	Root->RegisterComponent();
	for (const FTrafficBody& B : BodyTypes)
	{
		UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Game/VehicleVarietyPack/Meshes/SM_%s.SM_%s"), B.Mesh, B.Mesh));
		for (int32 p = 0; p < CarPaints; ++p)
		{
			UTrafficBodies* C = NewObject<UTrafficBodies>(Holder);
			C->SetStaticMesh(Mesh);
			if (UMaterialInterface* Paint = LoadObject<UMaterialInterface>(nullptr, *FString::Printf(TEXT("/Game/Area/Materials/M_carpaint_%d.M_carpaint_%d"), p, p)))
			{
				C->SetMaterialByName(B.PaintSlot, Paint);
			}
			C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			C->SetCanEverAffectNavigation(false);
			C->bAffectDynamicIndirectLighting = false;      // as the crowd: moving things in Lumen cost ~1 ms
			C->bAffectDistanceFieldLighting = false;
			C->SetupAttachment(Root);
			C->SetHasPerInstancePrevTransforms(true);       // so they don't smear
			C->RegisterComponent();
			Bodies.Add(C);
		}
	}
	for (int32 i = 0; i < CarBoxes; ++i)
	{
		UBoxComponent* Box = NewObject<UBoxComponent>(Holder);
		Box->SetBoxExtent(FVector(FTrafficSim::CarLength / 2.f, 95.f, 70.f));
		Box->SetCollisionProfileName(TEXT("BlockAllDynamic"));
		Box->SetCollisionResponseToChannel(ECC_Camera, ECR_Ignore);
		Box->SetCanEverAffectNavigation(false);
		Box->SetGenerateOverlapEvents(false);
		Box->SetupAttachment(Root);
		Box->RegisterComponent();
		Box->SetWorldLocation(FVector(0.f, 0.f, -100000.f));
		Boxes.Add(Box);
	}
	return true;
}

void UTrafficSubsystem::Populate(const FVector2f& Origin, const FVector2f& Forward, int32 Want)
{
	auto InView = [&](const FVector2f& P)
	{
		const FVector2f To = P - Origin;
		const float D = To.Size();
		return D < CarFarSight && FVector2f::DotProduct(Forward, To) > 0.45f * D;
	};
	// Gone: left behind, or stuck for good, and nobody looking. Or too many for the time of day.
	for (int32 i = Sim.Cars.Num() - 1; i >= 0; --i)
	{
		const FTrafficState& C = Sim.Cars[i];
		const float D = FVector2f::Distance(C.Pos, Origin);
		if (!InView(C.Pos) && (D > CarDespawnRange || (C.Still > 20.f && D > 1500.f) || (Sim.Cars.Num() > Want && D > 3000.f)))
		{
			Sim.Remove(i);
		}
	}
	int32 Need = FMath::Min(Want - Sim.Cars.Num(), 40);
	if (Need <= 0)
	{
		return;
	}
	// The first fill is anywhere round about; after that they turn up where nobody's looking.
	const bool bFirst = Sim.Cars.Num() < Want / 2;
	TArray<int32> Near;
	TArray<float> Acc;
	float Total = 0.f;
	for (const TPair<int32, FVector2f>& S : Starts)
	{
		const float D = FVector2f::Distance(S.Value, Origin);
		if (D < (bFirst ? CarFirstMin : CarSpawnMin) || D > CarSpawnMax || (!bFirst && InView(S.Value)))
		{
			continue;
		}
		const FMapLane& L = Sim.GetLanes()->Lanes[S.Key];
		Total += L.Length() * (L.Mph >= 30.f ? 3.f : 1.f);     // the through roads are busier
		Near.Add(S.Key);
		Acc.Add(Total);
	}
	for (int32 Tries = 0; Near.Num() && Need > 0 && Tries < 120; ++Tries)
	{
		const int32 Lane = Near[FMath::Min(Algo::LowerBound(Acc, Rng.FRand() * Total), Near.Num() - 1)];
		int32 Body = 0;
		for (float R = Rng.FRand(); Body < 3 && R > BodyTypes[Body].Share; ++Body)
		{
			R -= BodyTypes[Body].Share;
		}
		Need -= Sim.Spawn(Lane, Rng.FRand() * Sim.GetLanes()->Lanes[Lane].Length(), Body * CarPaints + Rng.RandRange(0, CarPaints - 1));
	}
}

void UTrafficSubsystem::Draw(float DeltaSeconds)
{
	TArray<TArray<FTransform>> Now, Before;
	Now.SetNum(Bodies.Num());
	Before.SetNum(Bodies.Num());
	for (const FTrafficState& C : Sim.Cars)
	{
		const FRotator Heading(0.f, FMath::RadiansToDegrees(FMath::Atan2(C.Dir.Y, C.Dir.X)), 0.f);
		const float Lift = BodyTypes[C.Kind / CarPaints].Lift;
		const FVector2f Was = C.Pos - C.Dir * (C.Speed * DeltaSeconds);
		Now[C.Kind].Emplace(Heading, FVector(C.Pos.X, C.Pos.Y, Lift));
		Before[C.Kind].Emplace(Heading, FVector(Was.X, Was.Y, Lift));
	}
	for (int32 i = 0; i < Bodies.Num(); ++i)
	{
		UTrafficBodies* B = Bodies[i];
		while (B->GetInstanceCount() > Now[i].Num())
		{
			B->RemoveInstance(B->GetInstanceCount() - 1);
		}
		while (B->GetInstanceCount() < Now[i].Num())
		{
			B->AddInstance(Now[i][B->GetInstanceCount()], true);
		}
		if (Now[i].Num())
		{
			// Not "render state dirty": that rebuilds the proxy. The instance data alone goes across.
			B->BatchUpdateInstancesTransforms(0, Now[i], Before[i], true, false, false);
		}
	}
}

void UTrafficSubsystem::MoveBoxes()
{
	const APawn* Player = GetWorld()->GetFirstPlayerController() ? GetWorld()->GetFirstPlayerController()->GetPawn() : nullptr;
	TArray<TPair<float, int32>> Near;
	if (Player)
	{
		const FVector2f At = FlatOf(Player->GetActorLocation());
		for (int32 i = 0; i < Sim.Cars.Num(); ++i)
		{
			const float D = FVector2f::DistSquared(Sim.Cars[i].Pos, At);
			if (D < FMath::Square(3000.f))
			{
				Near.Emplace(D, i);
			}
		}
		Near.Sort([](const TPair<float, int32>& A, const TPair<float, int32>& B) { return A.Key < B.Key; });
	}
	for (int32 i = 0; i < Boxes.Num(); ++i)
	{
		if (i < Near.Num())
		{
			const FTrafficState& C = Sim.Cars[Near[i].Value];
			const FRotator Heading(0.f, FMath::RadiansToDegrees(FMath::Atan2(C.Dir.Y, C.Dir.X)), 0.f);
			Boxes[i]->SetWorldLocationAndRotation(FVector(C.Pos.X, C.Pos.Y, 80.f), Heading, false, nullptr, ETeleportType::TeleportPhysics);
		}
		else if (Boxes[i]->GetComponentLocation().Z > -50000.f)
		{
			Boxes[i]->SetWorldLocation(FVector(0.f, 0.f, -100000.f), false, nullptr, ETeleportType::TeleportPhysics);
		}
	}
}

void UTrafficSubsystem::Tick(float DeltaSeconds)
{
	APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (!IsWanted() || !PC || !PC->PlayerCameraManager)
	{
		if (Holder && Sim.Cars.Num())
		{
			while (Sim.Cars.Num())
			{
				Sim.Remove(Sim.Cars.Num() - 1);
			}
			Draw(0.f);
			MoveBoxes();
		}
		return;
	}
	if (!Holder && !Start())
	{
		Mode = 0;
		return;
	}
	const double Before = FPlatformTime::Seconds();
	const float Dt = FMath::Min(DeltaSeconds, 0.05f);      // a hitch slows the traffic rather than throwing it

	const FVector Camera = PC->PlayerCameraManager->GetCameraLocation();
	const FVector2f Origin = FlatOf(Camera);
	UCrowdSubsystem* Crowd = GetWorld()->GetSubsystem<UCrowdSubsystem>();
	Accum += DeltaSeconds;
	if (Accum >= 0.25f)
	{
		Accum = 0.f;
		const int32 Want = FMath::RoundToInt(FMath::Min(MaxCars, Room) * (Crowd ? Crowd->Density() : 1.f));
		Populate(Origin, FlatOf(PC->PlayerCameraManager->GetCameraRotation().Vector()).GetSafeNormal(), Want);
	}

	// What they mustn't drive through: anyone on foot or on the move, the crowd, and cars left standing.
	TArray<FVector3f> People, Standing;
	if (Crowd)
	{
		Crowd->GetPeople(People);
	}
	for (TActorIterator<APawn> It(GetWorld()); It; ++It)
	{
		if (It->IsHidden() || It->GetActorLocation().Z > 400.f)      // a free camera isn't in the road
		{
			continue;
		}
		const FVector2f At = FlatOf(It->GetActorLocation());
		if (It->IsA<AStrangeCar>())
		{
			const FVector2f Nose = FlatOf(It->GetActorForwardVector());
			TArray<FVector3f>& In = It->GetVelocity().SizeSquared2D() < FMath::Square(50.f) ? Standing : People;
			for (const float Along : {-150.f, 0.f, 150.f})
			{
				const FVector2f P = At + Nose * Along;
				In.Emplace(P.X, P.Y, 95.f);
			}
		}
		else
		{
			People.Emplace(At.X, At.Y, 40.f);
		}
	}

	Sim.Step(Dt, People, Standing);
	Draw(Dt);
	MoveBoxes();

	StepSeconds += FPlatformTime::Seconds() - Before;
	++Steps;
	if (GetWorld()->GetTimeSeconds() >= NextLog)
	{
		NextLog = GetWorld()->GetTimeSeconds() + 5.0;
		int32 Moving = 0, Stuck = 0;
		for (const FTrafficState& C : Sim.Cars)
		{
			Moving += C.Speed > 100.f;
			Stuck += C.Still > 30.f;
		}
		UE_LOG(LogStrangeTime, Display, TEXT("Traffic: %d of %d, %d moving, %d stuck, %.3f ms game thread"),
			Sim.Cars.Num(), FMath::Min(MaxCars, Room), Moving, Stuck, 1000.0 * StepSeconds / Steps);
		StepSeconds = 0.0;
		Steps = 0;
	}
}

int32 UTrafficSubsystem::Find(const FVector& At, float Radius) const
{
	int32 Best = INDEX_NONE;
	float BestD = FMath::Square(Radius);
	for (int32 i = 0; i < Sim.Cars.Num(); ++i)
	{
		const float D = FVector2f::DistSquared(Sim.Cars[i].Pos, FlatOf(At));
		if (D < BestD)
		{
			BestD = D;
			Best = i;
		}
	}
	return Best;
}

void UTrafficSubsystem::Fill(int32 Car, FTrafficCar& Out) const
{
	const FTrafficState& C = Sim.Cars[Car];
	const int32 Body = C.Kind / CarPaints;
	Out.Body = static_cast<EStrangeBody>(Body);
	Out.Paint = Bodies[C.Kind]->GetMaterial(Bodies[C.Kind]->GetMaterialIndex(BodyTypes[Body].PaintSlot));
	Out.At = FTransform(FRotator(0.f, FMath::RadiansToDegrees(FMath::Atan2(C.Dir.Y, C.Dir.X)), 0.f), FVector(C.Pos.X, C.Pos.Y, BodyTypes[Body].Lift));
	Out.Speed = C.Speed;
}

bool UTrafficSubsystem::Peek(const FVector& At, float Radius, FTrafficCar& Out) const
{
	const int32 i = Find(At, Radius);
	if (i != INDEX_NONE)
	{
		Fill(i, Out);
	}
	return i != INDEX_NONE;
}

bool UTrafficSubsystem::Take(const FVector& At, float Radius, FTrafficCar& Out)
{
	const int32 i = Find(At, Radius);
	if (i == INDEX_NONE)
	{
		return false;
	}
	Fill(i, Out);
	Sim.Remove(i);
	Draw(0.f);
	MoveBoxes();       // its box goes with it, before anything is spawned inside it
	return true;
}
