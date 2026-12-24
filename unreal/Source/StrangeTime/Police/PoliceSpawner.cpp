#include "PoliceSpawner.h"

#include "PoliceBrain.h"
#include "../BenchSubsystem.h"
#include "../Player/HeatComponent.h"
#include "../Player/MeleeComponent.h"
#include "../Player/StrangeTimeGameMode.h"
#include "../StrangeTime.h"
#include "../UI/MapData.h"

#include "AIController.h"
#include "Engine/World.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"

static TAutoConsoleVariable<int32> CVarPrewarm(TEXT("st.PolicePrewarm"), 1,
	TEXT("1: make the first officer at the start, hidden, for the first real spawn to take. 0: make it when needed (the hitch)."));

// The two police faces (make_neil.py --cop=...).
static const TCHAR* Looks[] = {TEXT("/Game/Characters/Police/CopWalter/BP_CopWalter.BP_CopWalter_C"),
	TEXT("/Game/Characters/Police/CopJorge/BP_CopJorge.BP_CopJorge_C")};

// An officer's look is its own actor, attached (Dress): hiding the character leaves the look standing there.
static void Hide(ACharacter* Who, bool bHide)
{
	TArray<AActor*> All;
	Who->GetAttachedActors(All, true, true);
	All.Add(Who);
	for (AActor* A : All)
	{
		A->SetActorHiddenInGame(bHide);
	}
}

bool UPoliceSpawner::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}

TStatId UPoliceSpawner::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UPoliceSpawner, STATGROUP_Tickables);
}

void UPoliceSpawner::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	// Before the first frame, and held: what an officer would otherwise load as they spawn, mid-chase.
	// Both faces (~250 ms), and the engine's two hair solvers, which a simulated groom loads as it
	// registers (~100 ms; GroomComponent.cpp has these paths).
	int32 Police = 0;
	FParse::Value(FCommandLine::Get(), TEXT("Police="), Police);
	if (!CVarPrewarm.GetValueOnGameThread() || !(InWorld.GetAuthGameMode<AStrangeTimeGameMode>() || Police > 0))
	{
		return;
	}
	const double From = FPlatformTime::Seconds();
	for (const TCHAR* Path : {Looks[0], Looks[1], TEXT("/HairStrands/Emitters/StableSpringsSystem.StableSpringsSystem"),
		TEXT("/HairStrands/Emitters/StableRodsSystem.StableRodsSystem")})
	{
		if (UObject* Loaded = LoadObject<UObject>(nullptr, Path))
		{
			Held.Add(Loaded);
		}
	}
	UE_LOG(LogStrangeTime, Display, TEXT("Police: %d assets loaded at the level's start in %.0f ms"), Held.Num(), (FPlatformTime::Seconds() - From) * 1000.0);
}

void UPoliceSpawner::ApplySight(UHeatComponent* Heat, bool bSeen)
{
	if (Heat)
	{
		Heat->bCopSeesPlayer = bSeen;
	}
}

void UPoliceSpawner::Arrested(AActor*, AActor* Target)
{
	OnArrested.Broadcast(Target);
}

UClass* UPoliceSpawner::OfficerClass(AActor* Target) const
{
	AStrangeTimeGameMode* GM = GetWorld()->GetAuthGameMode<AStrangeTimeGameMode>();
	UClass* Class = GM ? GM->Character.LoadSynchronous() : nullptr;
	if (!Class)
	{
		// Not the game mode (a bench): the walker's own class.
		if (const ACharacter* W = Target ? Cast<ACharacter>(Target) : nullptr)
		{
			Class = W->GetClass();
		}
	}
	return Class;
}

ACharacter* UPoliceSpawner::MakeBody(UClass* Class, const FVector& Pos, const FRotator& Rot)
{
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AdjustIfPossibleButAlwaysSpawn;
	ACharacter* C = GetWorld()->SpawnActor<ACharacter>(Class, Pos, Rot, Params);
	if (!C)
	{
		return nullptr;
	}
	// The two faces take turns, so a chase gets both; the other one stands in if one is missing, and
	// Kane's look if neither is made.
	UClass* Look = nullptr;
	const int32 First = Bodies++ % 2;
	for (int32 i = 0; i < 2 && !Look; ++i)
	{
		Look = LoadClass<AActor>(nullptr, Looks[(First + i) % 2]);
	}
	if (!Look)
	{
		Look = LoadClass<AActor>(nullptr, TEXT("/Game/Characters/Kane/BP_Kane.BP_Kane_C"));
	}
	if (Look)
	{
		AStrangeTimeGameMode::Dress(C, Look);
		UE_LOG(LogStrangeTime, Display, TEXT("Officer dressed as %s"), *Look->GetName());
	}
	return C;
}

void UPoliceSpawner::PreWarm(AActor* Target)
{
	// The first officer costs a few hundred ms (the Game Animation Sample's character, then the face's
	// textures), a hitch in the middle of a chase. So make one at the start, parked and hidden at the
	// player's feet, and the first real spawn takes it.
	UClass* Class = OfficerClass(Target);
	if (!Class)
	{
		return;
	}
	Spare = MakeBody(Class, Target->GetActorLocation() + FVector(0, 0, 300.0), FRotator::ZeroRotator);
	if (Spare)
	{
		Hide(Spare, true);
		Spare->SetActorEnableCollision(false);
		if (UCharacterMovementComponent* Move = Spare->GetCharacterMovement())
		{
			Move->DisableMovement();
		}
	}
}

ACharacter* UPoliceSpawner::SpawnOfficer(const FVector2f& At, AActor* Target)
{
	UWorld* World = GetWorld();
	UClass* Class = OfficerClass(Target);
	if (!Class)
	{
		return nullptr;
	}
	// The floor under the spot.
	FHitResult Floor;
	FVector Pos(At.X, At.Y, Target->GetActorLocation().Z);
	if (World->LineTraceSingleByChannel(Floor, FVector(At.X, At.Y, Pos.Z + 3000.0), FVector(At.X, At.Y, Pos.Z - 3000.0), ECC_WorldStatic))
	{
		Pos.Z = Floor.ImpactPoint.Z + 100.0;
	}
	const FRotator Face(0.0, (Target->GetActorLocation() - Pos).Rotation().Yaw, 0.0);
	ACharacter* C = nullptr;
	if (Spare)
	{
		C = Spare;
		Spare = nullptr;
		C->TeleportTo(Pos, Face);
		Hide(C, false);
		C->SetActorEnableCollision(true);
		if (UCharacterMovementComponent* Move = C->GetCharacterMovement())
		{
			Move->SetMovementMode(MOVE_Walking);
		}
	}
	else
	{
		C = MakeBody(Class, Pos, Face);
	}
	if (!C)
	{
		return nullptr;
	}
	C->AIControllerClass = AAIController::StaticClass();
	C->SpawnDefaultController();

	UMeleeComponent* Melee = NewObject<UMeleeComponent>(C, TEXT("Melee"));
	Melee->RegisterComponent();
	UPoliceBrain* Brain = NewObject<UPoliceBrain>(C, TEXT("PoliceBrain"));
	Brain->RegisterComponent();
	Brain->Target = Target;
	Brain->OnArrested.AddUObject(this, &UPoliceSpawner::Arrested);

	Officers.Add(C);
	return C;
}

void UPoliceSpawner::Tick(float)
{
	UWorld* World = GetWorld();
	const double Now = World->GetTimeSeconds();

	if (!bBenchDone)
	{
		bBenchDone = true;
		FParse::Value(FCommandLine::Get(), TEXT("Police="), BenchCount);
	}
	APlayerController* PC = World->GetFirstPlayerController();
	AActor* Target = TargetOverride.Get();
	if (!Target)
	{
		if (UBenchSubsystem* B = World->GetGameInstance() ? World->GetGameInstance()->GetSubsystem<UBenchSubsystem>() : nullptr)
		{
			Target = B->GetWalker();
		}
	}
	if (!Target && PC)
	{
		Target = PC->GetPawn();
	}
	if (!Target)
	{
		return;
	}

	// Once the world has settled: have an officer ready for the first spawn.
	if (!bWarmed && Now > 2.0 && CVarPrewarm.GetValueOnGameThread() && (World->GetAuthGameMode<AStrangeTimeGameMode>() || BenchCount > 0))
	{
		bWarmed = true;
		PreWarm(Target);
	}

	Officers.RemoveAll([](const TWeakObjectPtr<ACharacter>& O) { return !O.IsValid(); });
	UHeatComponent* Heat = nullptr;
	if (AGameModeBase* GM = World->GetAuthGameMode())
	{
		Heat = GM->FindComponentByClass<UHeatComponent>();
	}
	const int32 Want = BenchCount > 0 ? BenchCount : (Heat ? Heat->Heat * 2 : 0);

	// Keep enough officers around: one every 1.5 s, on a road, out of sight if we can.
	if (Officers.Num() < Want && Now >= NextSpawn)
	{
		NextSpawn = Now + (BenchCount > 0 ? 0.1 : 1.5);
		if (TSharedPtr<const FMapData> Data = FMapData::Get(FMapData::AreaForMap(World->GetMapName())))
		{
			const FVector Me = Target->GetActorLocation();
			FVector2f Spot;
			for (int32 Try = 0; Try < 8; ++Try)
			{
				if (!Data->RandomRoadSpot(FVector2f(Me.X, Me.Y), SpawnMin, SpawnMax, Rng, Spot))
				{
					break;
				}
				FHitResult Hit;
				const bool bHidden = World->LineTraceSingleByChannel(Hit, FVector(Spot.X, Spot.Y, Me.Z + 160.0), Me + FVector(0, 0, 160.0), ECC_Visibility);
				if (bHidden || Try == 7 || BenchCount > 0)
				{
					SpawnOfficer(Spot, Target);
					break;
				}
			}
		}
	}

	// Bin any left miles behind (they respawn closer).
	for (int32 i = Officers.Num() - 1; i >= 0; --i)
	{
		ACharacter* O = Officers[i].Get();
		if (BenchCount == 0 && FVector::Dist2D(O->GetActorLocation(), Target->GetActorLocation()) > DespawnRange)
		{
			O->Destroy();
			Officers.RemoveAt(i);
		}
	}

	// Who can see the player: an upright officer in range with a clear line.
	if (Heat && Now >= NextSight)
	{
		NextSight = Now + 0.2;
		bool bSeen = false;
		for (const TWeakObjectPtr<ACharacter>& O : Officers)
		{
			const UPoliceBrain* Brain = O->FindComponentByClass<UPoliceBrain>();
			if (!O.IsValid() || (Brain && Brain->IsDown()) || FVector::Dist2D(O->GetActorLocation(), Target->GetActorLocation()) > SightRange)
			{
				continue;
			}
			FCollisionQueryParams Ignore(TEXT("CopSight"), false, O.Get());
			Ignore.AddIgnoredActor(Target);
			FHitResult Hit;
			if (!World->LineTraceSingleByChannel(Hit, O->GetActorLocation() + FVector(0, 0, 70.0), Target->GetActorLocation() + FVector(0, 0, 70.0), ECC_Visibility, Ignore))
			{
				bSeen = true;
				break;
			}
		}
		ApplySight(Heat, bSeen);
	}
}
