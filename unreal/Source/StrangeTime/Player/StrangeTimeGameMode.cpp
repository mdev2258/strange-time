#include "StrangeTimeGameMode.h"

#include "SwitchManager.h"
#include "ThirdPersonCamera.h"
#include "../StrangeTime.h"
#include "AIController.h"
#include "Animation/AnimInstance.h"
#include "Components/SkeletalMeshComponent.h"
#include "EngineUtils.h"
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
	PlayerControllerClass = AStrangeTimePlayerController::StaticClass();
	Switcher = CreateDefaultSubobject<USwitchManager>(TEXT("Switcher"));
}

void AStrangeTimeGameMode::InitGame(const FString& MapName, const FString& Options, FString& ErrorMessage)
{
	Super::InitGame(MapName, Options, ErrorMessage);
	bCompanion = UGameplayStatics::GetIntOption(Options, TEXT("companion"), 1) != 0;
	SwitchAt = UGameplayStatics::GetIntOption(Options, TEXT("switchat"), -1);
	bBlackoutTest = UGameplayStatics::GetIntOption(Options, TEXT("blackout"), 0) != 0;
	const FString Mode = UGameplayStatics::ParseOption(Options, TEXT("mode")).ToLower();
	if (!Mode.IsEmpty())
	{
		Switcher->Mode = Mode == TEXT("buddy") ? ESwitchMode::Buddy : Mode == TEXT("merged") ? ESwitchMode::Merged
			: Mode == TEXT("solo") ? ESwitchMode::Solo : ESwitchMode::Sky;
	}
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
	}
	return Pawn;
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
	Switcher->Start(PC, { Neil, Kane });
	if (SwitchAt >= 0.f)
	{
		FTimerHandle Handle;
		GetWorldTimerManager().SetTimer(Handle, FTimerDelegate::CreateLambda([this] { bBlackoutTest ? Switcher->Blackout() : Switcher->SwitchPressed(); }), FMath::Max(SwitchAt, 0.1f), false);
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
	}
	return Look;
}
