#include "StrangeTimeGameMode.h"
#include "StoryRunner.h"

#include "CharacterProfile.h"
#include "HeatComponent.h"
#include "MeleeComponent.h"
#include "../Police/PoliceBrain.h"
#include "../Police/PoliceSpawner.h"
#include "SwitchManager.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "ThirdPersonCamera.h"
#include "../StrangeTime.h"
#include "AIController.h"
#include "../Vehicles/StrangeCar.h"
#include "Animation/AnimInstance.h"
#include "Components/CapsuleComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "EngineUtils.h"
#include "Containers/Ticker.h"
#include "GameFramework/Character.h"
#include "GameFramework/PlayerStart.h"
#include "Kismet/GameplayStatics.h"

AStrangeTimeGameMode::AStrangeTimeGameMode()
{
	// Paths, not loaded classes: loading blueprints while the module starts up (before the
	// plugins' structs exist) breaks them, and the MetaHuman's retarget with them.
	Character = TSoftClassPtr<APawn>(FSoftObjectPath(TEXT("/Game/Blueprints/SandboxCharacter_CMC.SandboxCharacter_CMC_C")));
	Look = TSoftClassPtr<AActor>(FSoftObjectPath(TEXT("/Game/Characters/Neil/BP_Neil.BP_Neil_C")));
	CompanionLook = TSoftClassPtr<AActor>(FSoftObjectPath(TEXT("/Game/Characters/Kane/BP_Kane.BP_Kane_C")));
	NeilProfile = TSoftObjectPtr<UCharacterProfile>(FSoftObjectPath(TEXT("/Game/Characters/Neil/DA_Neil.DA_Neil")));
	KaneProfile = TSoftObjectPtr<UCharacterProfile>(FSoftObjectPath(TEXT("/Game/Characters/Kane/DA_Kane.DA_Kane")));
	PlayerControllerClass = AStrangeTimePlayerController::StaticClass();
	Switcher = CreateDefaultSubobject<USwitchManager>(TEXT("Switcher"));
	Heat = CreateDefaultSubobject<UHeatComponent>(TEXT("Heat"));
}

void AStrangeTimeGameMode::InitGame(const FString& MapName, const FString& Options, FString& ErrorMessage)
{
	Super::InitGame(MapName, Options, ErrorMessage);
	bCompanion = UGameplayStatics::GetIntOption(Options, TEXT("companion"), 1) != 0;
	bHud = UGameplayStatics::GetIntOption(Options, TEXT("hud"), 1) != 0;
	EnterAt = UGameplayStatics::GetIntOption(Options, TEXT("enterat"), -1);
	LeaveAt = UGameplayStatics::GetIntOption(Options, TEXT("leaveat"), -1);
	SwitchAgainAt = UGameplayStatics::GetIntOption(Options, TEXT("switchagain"), -1);
	HeatAt = UGameplayStatics::GetIntOption(Options, TEXT("heat"), -1);
	HeatDelay = UGameplayStatics::GetIntOption(Options, TEXT("heatat"), 3);
	PunchFrom = UGameplayStatics::GetIntOption(Options, TEXT("punch"), -1);
	SwitchAt = UGameplayStatics::GetIntOption(Options, TEXT("switchat"), -1);
	bBlackoutTest = UGameplayStatics::GetIntOption(Options, TEXT("blackout"), 0) != 0;
	bGlitchTest = UGameplayStatics::GetIntOption(Options, TEXT("glitch"), 0) != 0;
	const FString Mode = UGameplayStatics::ParseOption(Options, TEXT("mode")).ToLower();
	if (!Mode.IsEmpty())
	{
		Switcher->Mode = Mode == TEXT("buddy") ? ESwitchMode::Buddy : Mode == TEXT("merged") ? ESwitchMode::Merged
			: Mode == TEXT("solo") ? ESwitchMode::Solo : ESwitchMode::Sky;
	}
	NeilData = NeilProfile.LoadSynchronous();
	KaneData = KaneProfile.LoadSynchronous();
	if (UClass* Class = Character.LoadSynchronous())
	{
		DefaultPawnClass = Class;
	}
}

AActor* AStrangeTimeGameMode::ChoosePlayerStart_Implementation(AController* Player)
{
	for (TActorIterator<APlayerStart> It(GetWorld()); It; ++It)
	{
		if (It->PlayerStartTag == TEXT("Neil_Start"))
		{
			return *It;
		}
	}
	return Super::ChoosePlayerStart_Implementation(Player);
}

APawn* AStrangeTimeGameMode::SpawnDefaultPawnAtTransform_Implementation(AController* NewPlayer, const FTransform& SpawnTransform)
{
	APawn* Pawn = Super::SpawnDefaultPawnAtTransform_Implementation(NewPlayer, SpawnTransform);
	if (ACharacter* Spawned = Cast<ACharacter>(Pawn))
	{
		Dress(Spawned, Look.LoadSynchronous());
		ApplyProfile(Spawned, NeilData);
	}
	return Pawn;
}

UCharacterProfile* AStrangeTimeGameMode::ProfileOf(const APawn* Who) const
{
	return Who && Who == Companion.Get() ? KaneData.Get() : NeilData.Get();
}

void AStrangeTimeGameMode::ApplyProfile(ACharacter* Who, UCharacterProfile* Profile) const
{
	if (!Who || !Profile)
	{
		UE_LOG(LogStrangeTime, Warning, TEXT("No profile for %s"), *GetNameSafe(Who));
		return;
	}
	// The sample's gaits keep their speeds as vectors (forward, strafe, backward) on the character:
	// scale each gait's so its forward speed is the profile's. Walk is the walk key; run and sprint
	// both go at the profile's top speed (Neil's jog is as fast as he gets; Kane's is quick).
	auto Scale = [Who](const TCHAR* Name, float Forward) -> double
	{
		const FStructProperty* P = FindFProperty<FStructProperty>(Who->GetClass(), Name);
		FVector* V = P && P->Struct == TBaseStructure<FVector>::Get() ? P->ContainerPtrToValuePtr<FVector>(Who) : nullptr;
		if (V && V->X > 0.0)
		{
			*V *= Forward / V->X;
			return V->X;
		}
		UE_LOG(LogStrangeTime, Warning, TEXT("%s has no %s to set"), *Who->GetName(), Name);
		return 0.0;
	};
	const double Walk = Scale(TEXT("WalkSpeeds"), Profile->WalkSpeed);
	const double Run = Scale(TEXT("RunSpeeds"), Profile->SprintSpeed);
	const double Sprint = Scale(TEXT("SprintSpeeds"), Profile->SprintSpeed);
	if (UCharacterMovementComponent* Move = Who->GetCharacterMovement())
	{
		Move->JumpZVelocity = Profile->JumpVelocity;
	}
	// Fists and health, so he can punch and the police can hit back.
	UMeleeComponent* Fists = Who->FindComponentByClass<UMeleeComponent>();
	if (!Fists)
	{
		Fists = NewObject<UMeleeComponent>(Who, TEXT("Melee"));
		Fists->RegisterComponent();
		Fists->OnPunchLanded.AddUObject(const_cast<AStrangeTimeGameMode*>(this), &AStrangeTimeGameMode::PunchLanded);
	}
	Fists->PunchDamage = Profile->PunchDamage;
	Fists->PunchCooldown = Profile->PunchCooldown;
	UE_LOG(LogStrangeTime, Log, TEXT("%s runs on %s: walk %.0f, run %.0f, sprint %.0f, jump %.0f cm/s"), *Who->GetName(), *GetNameSafe(Profile),
		Walk, Run, Sprint, Profile->JumpVelocity);
}

void AStrangeTimeGameMode::FinishRestartPlayer(AController* NewPlayer, const FRotator& StartRotation)
{
	// Looking a little down on him, as camera_rig.gd starts (pitch -0.3 rad).
	Super::FinishRestartPlayer(NewPlayer, FRotator(-17.2, StartRotation.Yaw, 0.0));

	APlayerController* PC = Cast<APlayerController>(NewPlayer);
	APawn* Neil = NewPlayer->GetPawn();
	if (!bCompanion || !PC || !Neil || Companion.IsValid())
	{
		return;
	}
	// Kane beside him, the same character class in his own MetaHuman, standing about on an AI controller.
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AdjustIfPossibleButAlwaysSpawn;
	APawn* Kane = GetWorld()->SpawnActor<APawn>(Neil->GetClass(),
		Neil->GetActorLocation() + Neil->GetActorRightVector() * 150.0, Neil->GetActorRotation(), Params);
	if (!Kane)
	{
		UE_LOG(LogStrangeTime, Error, TEXT("Couldn't spawn Kane beside Neil"));
		return;
	}
	Kane->AIControllerClass = AAIController::StaticClass();
	Kane->SpawnDefaultController();
	Dress(Cast<ACharacter>(Kane), CompanionLook.LoadSynchronous());
	Companion = Kane;
	ApplyProfile(Cast<ACharacter>(Kane), KaneData);
	Switcher->Start(PC, { Neil, Kane });
	if (Switcher->Mode == ESwitchMode::Merged)
	{
		Vanish(Cast<ACharacter>(Kane));   // one body: he's not here until a blackout brings him
	}
	FString StoryName;
	if (FParse::Value(FCommandLine::Get(), TEXT("Story="), StoryName) && StoryName.Equals(TEXT("m3"), ESearchCase::IgnoreCase))
	{
		Story = NewObject<UStoryRunner>(this);
		Story->Start(this);
	}
	if (SwitchAt >= 0.f)
	{
		FTimerHandle Handle;
		GetWorldTimerManager().SetTimer(Handle, FTimerDelegate::CreateLambda([this]
		{
			if (bBlackoutTest) { Switcher->Blackout(); }
			else if (bGlitchTest) { Switcher->GlitchSwitch(); }
			else { Switcher->SwitchPressed(); }
		}), FMath::Max(SwitchAt, 0.1f), false);
	}
	// More test hooks: E, E again, and Tab again, so the benches can show the car stuff.
	auto Later = [this](float At, TFunction<void()> Do)
	{
		if (At >= 0.f)
		{
			FTimerHandle Handle;
			GetWorldTimerManager().SetTimer(Handle, FTimerDelegate::CreateLambda(MoveTemp(Do)), FMath::Max(At, 0.1f), false);
		}
	};
	Later(EnterAt, [this, PC]
	{
		// The test hook walks him to the nearest parked car first: nobody's standing by one at the spawn.
		FTransform Parked;
		if (APawn* Now = PC->GetPawn(); Now && AStrangeCar::FindParked(GetWorld(), Now->GetActorLocation(), 4000.f, &Parked))
		{
			Now->SetActorLocation(Parked.GetLocation() + Parked.GetRotation().GetRightVector() * 220.0 + FVector(0.0, 0.0, 100.0));
				if (APawn* Other = Switcher->GetOther(); Other && !IsAbsent(Other))
				{
					Other->SetActorLocation(Now->GetActorLocation() + Now->GetActorForwardVector() * 150.0);   // stood beside him
				}
		}
		Interact(PC);
	});
	Later(LeaveAt, [this, PC] { Interact(PC); });
	Later(SwitchAgainAt, [this] { Switcher->SwitchPressed(); });
	Later(HeatAt >= 0 ? static_cast<float>(HeatDelay) : -1.f, [this]
	{
		Heat->SetHeat(HeatAt);
		// Test hook: say how the chase is going, every 5 s.
		FTimerHandle Loop;
		GetWorldTimerManager().SetTimer(Loop, FTimerDelegate::CreateLambda([this]
		{
			const UPoliceSpawner* P = GetWorld()->GetSubsystem<UPoliceSpawner>();
			UE_LOG(LogStrangeTime, Display, TEXT("Heat %d, %d officers, seen %d"), Heat->Heat, P ? P->Officers.Num() : -1, Heat->bCopSeesPlayer);
		}), 5.f, true);
	});
	Later(PunchFrom, [this, PC]
	{
		// Test hook: throw a punch every 0.9 s from then on (so the shot catches different beats).
		FTimerHandle Loop;
		GetWorldTimerManager().SetTimer(Loop, FTimerDelegate::CreateLambda([this, PC] { Punch(PC); }), 0.9f, true);
	});
}

namespace
{
// Everyone dressed as a MetaHuman has two skeletons: the sample's (hidden, motion matched) and the MetaHuman's (retargeted
// from it). Four times a second, anyone whose MetaHuman hasn't been on screen lately has the sample's skeleton's pose
// left alone (movement still goes on, he just isn't posed), and the MetaHuman's own parts only pose when rendered.
struct FDressed
{
	TWeakObjectPtr<ACharacter> Who;
	TWeakObjectPtr<AActor> Look;
};
TArray<FDressed> GDressed;

bool BudgetAnimation(float)
{
	for (int32 I = GDressed.Num() - 1; I >= 0; --I)
	{
		ACharacter* Who = GDressed[I].Who.Get();
		AActor* Look = GDressed[I].Look.Get();
		if (!Who || !Look)
		{
			GDressed.RemoveAtSwap(I);
			continue;
		}
		bool bSeen = false;
		TInlineComponentArray<USkeletalMeshComponent*> Meshes(Look);
		for (const USkeletalMeshComponent* M : Meshes)
		{
			bSeen |= M->WasRecentlyRendered(0.4f);
		}
		Who->GetMesh()->VisibilityBasedAnimTickOption = bSeen ? EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones
			: EVisibilityBasedAnimTickOption::OnlyTickMontagesWhenNotRendered;
	}
	return true;
}
}

AActor* AStrangeTimeGameMode::Dress(ACharacter* Who, UClass* LookClass)
{
	if (!Who || !LookClass)
	{
		return nullptr;
	}
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	AActor* Look = Who->GetWorld()->SpawnActor<AActor>(LookClass, Who->GetActorTransform(), Params);
	if (!Look)
	{
		UE_LOG(LogStrangeTime, Error, TEXT("Couldn't spawn %s to dress %s"), *GetNameSafe(LookClass), *Who->GetName());
		return nullptr;
	}
	// The sample's own gameplay camera ticks on every character (15 a frame with the police out, ~0.4 ms of
	// game thread in an Insights trace) and nothing here looks through it: AThirdPersonCamera does.
	TInlineComponentArray<UActorComponent*> Parts(Who);
	for (UActorComponent* Part : Parts)
	{
		if (Part->GetClass()->GetName().Contains(TEXT("GameplayCameraComponent")))
		{
			Part->SetComponentTickEnabled(false);
			Part->Deactivate();
		}
	}
	Look->AttachToComponent(Who->GetMesh(), FAttachmentTransformRules::SnapToTargetNotIncludingScale);
	Who->GetMesh()->SetVisibility(false);
	Who->GetMesh()->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
	// A MetaHuman built by make_neil.py animates its body for Live Link; give it the sample's
	// retarget instead, which copies the pose of the mesh it's attached to.
	TInlineComponentArray<USkeletalMeshComponent*> Meshes(Look);
	for (USkeletalMeshComponent* M : Meshes)
	{
		if (M->GetName() == TEXT("Body") && !GetNameSafe(M->GetAnimClass()).Contains(TEXT("Retarget")))
		{
			M->ComponentTags.Insert(TEXT("RTG_UEFN_to_Metahuman_nrw"), 0);   // it picks its retargeter by the first tag
			M->SetAnimInstanceClass(LoadClass<UAnimInstance>(nullptr,
				TEXT("/Game/Blueprints/RetargetedCharacters/ABP_GenericRetarget.ABP_GenericRetarget_C")));
		}
		M->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;
	}
	if (GDressed.Num() == 0)
	{
		static FTSTicker::FDelegateHandle Handle = FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateStatic(&BudgetAnimation), 0.25f);
	}
	GDressed.Add({Who, Look});
	return Look;
}

AStrangeCar* AStrangeTimeGameMode::CarOf(const APawn* Who) const
{
	const TWeakObjectPtr<APawn> Key(const_cast<APawn*>(Who));
	const TWeakObjectPtr<AStrangeCar>* Car = Seats.Find(Key);
	if (!Car)
	{
		Car = Passengers.Find(Key);
	}
	return Car ? Car->Get() : nullptr;
}

APawn* AStrangeTimeGameMode::BodyOf(APawn* Who) const
{
	AStrangeCar* Car = CarOf(Who);
	return Car ? static_cast<APawn*>(Car) : Who;
}

bool AStrangeTimeGameMode::IsSeated(const APawn* Who) const
{
	return CarOf(Who) != nullptr;
}

void AStrangeTimeGameMode::Show(ACharacter* Who, bool bShow)
{
	Who->SetActorHiddenInGame(!bShow);
	TArray<AActor*> Dressed;
	Who->GetAttachedActors(Dressed, true, true);
	for (AActor* A : Dressed)
	{
		A->SetActorHiddenInGame(!bShow);
	}
}

void AStrangeTimeGameMode::Sit(ACharacter* Who, AStrangeCar* Car)
{
	// He sits in it, out of sight and out of the way: no collision, no walking, riding along.
	Who->GetCharacterMovement()->DisableMovement();
	Who->SetActorEnableCollision(false);
	Show(Who, false);
	Who->AttachToActor(Car, FAttachmentTransformRules::KeepWorldTransform);
}

void AStrangeTimeGameMode::Alight(ACharacter* Who, AStrangeCar* Car, bool bPassengerSide)
{
	// By the door, standing on the road: the driver's, or the same spot on the other side.
	FTransform Out = Car->GetDriverExit();
	if (bPassengerSide)
	{
		FVector Local = Car->GetActorTransform().InverseTransformPosition(Out.GetLocation());
		Local.Y = -Local.Y;
		Out.SetLocation(Car->GetActorTransform().TransformPosition(Local));
	}
	Out.AddToTranslation(FVector(0.0, 0.0, Who->GetCapsuleComponent()->GetScaledCapsuleHalfHeight()));
	Who->DetachFromActor(FDetachmentTransformRules::KeepWorldTransform);
	Who->SetActorLocationAndRotation(Out.GetLocation(), FRotator(0.0, Out.Rotator().Yaw, 0.0), false, nullptr, ETeleportType::TeleportPhysics);
	Who->SetActorEnableCollision(true);
	Who->GetCharacterMovement()->SetMovementMode(MOVE_Walking);
	Show(Who, true);
}

bool AStrangeTimeGameMode::SwapSeats(APawn* A, APawn* B)
{
	AStrangeCar* Car = CarOf(A);
	if (!Car || Car != CarOf(B))
	{
		return false;
	}
	APawn* Driver = Seats.Contains(TWeakObjectPtr<APawn>(A)) ? A : B;
	APawn* Rider = Driver == A ? B : A;
	Seats.Remove(Driver);
	Passengers.Remove(Rider);
	Seats.Add(Rider, Car);
	Passengers.Add(Driver, Car);
	// What it's like when he drives.
	if (const UCharacterProfile* Profile = ProfileOf(Rider))
	{
		Car->SetTopSpeed(Profile->TopSpeed);
		Car->Power = Profile->DrivePower;
	}
	UE_LOG(LogStrangeTime, Display, TEXT("Seats swapped in %s: %s drives, %s rides"), *Car->GetName(), *Rider->GetName(), *Driver->GetName());
	return true;
}

void AStrangeTimeGameMode::Vanish(ACharacter* Who)
{
	if (!Who)
	{
		return;
	}
	Seats.Remove(Who);
	Passengers.Remove(Who);
	Who->DetachFromActor(FDetachmentTransformRules::KeepWorldTransform);
	Who->GetCharacterMovement()->DisableMovement();
	Who->SetActorEnableCollision(false);
	Show(Who, false);
	Absent.Add(Who);
}

void AStrangeTimeGameMode::TakeOver(APawn* NewPawn, APawn* OldPawn)
{
	ACharacter* New = Cast<ACharacter>(NewPawn);
	ACharacter* Old = Cast<ACharacter>(OldPawn);
	if (!New || !Old || New == Old)
	{
		return;
	}
	AStrangeCar* Car = CarOf(Old);
	const bool bDriving = Seats.Contains(TWeakObjectPtr<APawn>(Old));
	const FVector At = Car ? Car->GetActorLocation() : Old->GetActorLocation();
	const FRotator Facing(0.0, Old->GetActorRotation().Yaw, 0.0);
	Vanish(Old);
	// If he was somewhere else (in another car, say), he leaves that.
	Seats.Remove(New);
	Passengers.Remove(New);
	New->DetachFromActor(FDetachmentTransformRules::KeepWorldTransform);
	Absent.Remove(New);
	New->SetActorEnableCollision(true);
	New->GetCharacterMovement()->SetMovementMode(MOVE_Walking);
	New->SetActorLocationAndRotation(At, Facing, false, nullptr, ETeleportType::TeleportPhysics);
	Show(New, true);
	if (Car)
	{
		Sit(New, Car);
		if (bDriving)
		{
			Seats.Add(New, Car);
			if (const UCharacterProfile* Profile = ProfileOf(New))
			{
				Car->SetTopSpeed(Profile->TopSpeed);
				Car->Power = Profile->DrivePower;
			}
		}
		else
		{
			Passengers.Add(New, Car);
		}
	}
	UE_LOG(LogStrangeTime, Display, TEXT("%s took over from %s at %s%s"), *New->GetName(), *Old->GetName(), *At.ToCompactString(),
		Car ? (bDriving ? TEXT(" at the wheel") : TEXT(" in the passenger seat")) : TEXT(""));
}

void AStrangeTimeGameMode::Interact(APlayerController* PC)
{
	if (!PC || Switcher->IsBusy())
	{
		return;
	}
	APawn* Now = PC->GetPawn();
	if (AStrangeCar* Driving = Cast<AStrangeCar>(Now))
	{
		Leave(PC, Driving);
		return;
	}
	ACharacter* Who = Cast<ACharacter>(Now);
	if (!Who)
	{
		return;
	}
	// A live car nobody's in within reach (the one you just left, say), else nick a parked one.
	// character.gd's reach: about 3.8 m.
	constexpr float Reach = 380.f;
	AStrangeCar* Car = nullptr;
	float Best = Reach;
	for (TActorIterator<AStrangeCar> It(GetWorld()); It; ++It)
	{
		const float D = FVector::Dist(It->GetActorLocation(), Who->GetActorLocation());
		if (D < Best && It->IsNickable() && !It->GetController())
		{
			Car = *It;
			Best = D;
		}
	}
	if (!Car)
	{
		Car = AStrangeCar::NickNearest(GetWorld(), Who->GetActorLocation(), Reach);
		if (Car)
		{
			Heat->ReportCrime(1, Heat->bCopSeesPlayer);   // nicking it
			UE_LOG(LogStrangeTime, Display, TEXT("Crime: nicked %s (heat %d, suspicion %.1f)"), *Car->GetName(), Heat->Heat, Heat->Suspicion);
		}
	}
	if (Car)
	{
		Enter(PC, Who, Car);
	}
}

void AStrangeTimeGameMode::Enter(APlayerController* PC, ACharacter* Who, AStrangeCar* Car)
{
	Sit(Who, Car);
	Seats.Add(Who, Car);
	// Buddy phase: the other one hops in beside him if he's close.
	if (Switcher->Mode == ESwitchMode::Buddy)
	{
		ACharacter* Other = Cast<ACharacter>(Switcher->GetOther());
		if (Other && Other != Who && !IsAbsent(Other) && !CarOf(Other) && FVector::Dist(Other->GetActorLocation(), Car->GetActorLocation()) < 800.f)
		{
			Sit(Other, Car);
			Passengers.Add(Other, Car);
			UE_LOG(LogStrangeTime, Display, TEXT("%s got in %s beside him"), *Other->GetName(), *Car->GetName());
		}
	}
	// What it's like when he drives (car.gd's drive_power, and Neil's 30 mph limiter).
	if (const UCharacterProfile* Profile = ProfileOf(Who))
	{
		Car->SetTopSpeed(Profile->TopSpeed);
		Car->Power = Profile->DrivePower;
	}
	PC->Possess(Car);
	Car->OnEntered(Who);
	// Behind it, a little down on it, as camera_rig.gd has it in a car (pitch -0.22).
	PC->SetControlRotation(FRotator(-12.6, Car->GetActorRotation().Yaw, 0.0));
	UE_LOG(LogStrangeTime, Display, TEXT("%s got in %s (top %.0f cm/s, power %.2f)"), *Who->GetName(), *Car->GetName(), Car->SpeedCap, Car->Power);
}

void AStrangeTimeGameMode::Leave(APlayerController* PC, AStrangeCar* Car)
{
	APawn* Driver = nullptr;
	for (const TPair<TWeakObjectPtr<APawn>, TWeakObjectPtr<AStrangeCar>>& Seat : Seats)
	{
		if (Seat.Value == Car)
		{
			Driver = Seat.Key.Get();
			break;
		}
	}
	ACharacter* Who = Cast<ACharacter>(Driver);
	if (!Who)
	{
		return;
	}
	Seats.Remove(Driver);
	Alight(Who, Car, false);
	// Whoever was riding gets out the other side.
	for (auto It = Passengers.CreateIterator(); It; ++It)
	{
		if (It.Value() == Car)
		{
			if (ACharacter* Rider = Cast<ACharacter>(It.Key().Get()))
			{
				Alight(Rider, Car, true);
				if (!Rider->GetController())   // no controller, no gravity: he'd stand there frozen
				{
					Rider->AIControllerClass = AAIController::StaticClass();
					Rider->SpawnDefaultController();
				}
			}
			It.RemoveCurrent();
		}
	}
	PC->Possess(Who);
	PC->SetControlRotation(FRotator(-17.2, Who->GetActorRotation().Yaw, 0.0));
	Car->OnExited(Who);
	UE_LOG(LogStrangeTime, Display, TEXT("%s got out of %s"), *Who->GetName(), *Car->GetName());
}

void AStrangeTimeGameMode::StartPlay()
{
	Super::StartPlay();
	if (UPoliceSpawner* Police = GetWorld()->GetSubsystem<UPoliceSpawner>())
	{
		Police->OnArrested.AddUObject(this, &AStrangeTimeGameMode::Arrested);
	}
}

void AStrangeTimeGameMode::Punch(APlayerController* PC)
{
	if (const APawn* Now = PC ? PC->GetPawn() : nullptr; Now && Switcher && !Switcher->IsBusy())
	{
		if (UMeleeComponent* Fists = Now->FindComponentByClass<UMeleeComponent>())
		{
			Fists->Punch();
		}
	}
}

void AStrangeTimeGameMode::PunchLanded(AActor* Victim)
{
	// wanted_manager.gd: hitting someone is a crime, once each; the other of the two doesn't count.
	if (!Victim || Victim == Companion.Get() || Assaulted.Contains(Victim))
	{
		return;
	}
	if (const APlayerController* PC = GetWorld()->GetFirstPlayerController(); PC && Victim == PC->GetPawn())
	{
		return;
	}
	Assaulted.Add(Victim);
	Heat->ReportCrime(1, Heat->bCopSeesPlayer);
	UE_LOG(LogStrangeTime, Display, TEXT("Crime: punched %s (heat %d, suspicion %.1f)"), *GetNameSafe(Victim), Heat->Heat, Heat->Suspicion);
}

void AStrangeTimeGameMode::Arrested(AActor* Target)
{
	APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (bBusted || !PC || !Target || Target != PC->GetPawn() || Switcher->IsBusy())
	{
		return;
	}
	bBusted = true;
	Switcher->bCanSwitch = false;
	Target->DisableInput(PC);
	UE_LOG(LogStrangeTime, Display, TEXT("Arrested: %s (heat %d)"), *Target->GetName(), Heat->Heat);
	// wanted_manager.gd's _busted(): a beat, black, wake up at the start with the heat gone, black off.
	// For now the start is Neil_Start rather than a custody suite.
	FTimerHandle H;
	GetWorldTimerManager().SetTimer(H, FTimerDelegate::CreateLambda([this, PC]
	{
		PC->PlayerCameraManager->StartCameraFade(0.f, 1.f, 0.6f, FLinearColor::Black, false, true);
		FTimerHandle H2;
		GetWorldTimerManager().SetTimer(H2, FTimerDelegate::CreateLambda([this, PC]
		{
			if (AStrangeCar* Car = Cast<AStrangeCar>(PC->GetPawn()))
			{
				Leave(PC, Car);
			}
			if (ACharacter* Who = Cast<ACharacter>(PC->GetPawn()))
			{
				if (const AActor* Start = ChoosePlayerStart(PC))
				{
					Who->TeleportTo(Start->GetActorLocation() + FVector(0.0, 0.0, 100.0), Start->GetActorRotation());
					PC->SetControlRotation(FRotator(-17.2, Start->GetActorRotation().Yaw, 0.0));
					UE_LOG(LogStrangeTime, Display, TEXT("Released: %s wakes at %s"), *Who->GetName(), *Start->GetActorLocation().ToCompactString());
				}
				if (AThirdPersonCamera* Cam = Cast<AThirdPersonCamera>(PC->PlayerCameraManager))
				{
					Cam->Snap(Who);
				}
			}
			Heat->Clear();
			Assaulted.Empty();
			FTimerHandle H3;
			GetWorldTimerManager().SetTimer(H3, FTimerDelegate::CreateLambda([this, PC]
			{
				PC->PlayerCameraManager->StartCameraFade(1.f, 0.f, 0.9f, FLinearColor::Black, false, false);
				FTimerHandle H4;
				GetWorldTimerManager().SetTimer(H4, FTimerDelegate::CreateLambda([this, PC]
				{
					if (APawn* P = PC->GetPawn())
					{
						P->EnableInput(PC);
					}
					Switcher->bCanSwitch = true;
					bBusted = false;
				}), 1.f, false);
			}), 0.8f, false);
		}), 0.9f, false);
	}), 1.0f, false);
}
