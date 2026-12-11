#include "StrangeTimeGameMode.h"

#include "ThirdPersonCamera.h"
#include "../StrangeTime.h"
#include "Animation/AnimInstance.h"
#include "Components/SkeletalMeshComponent.h"
#include "EngineUtils.h"
#include "GameFramework/Character.h"
#include "GameFramework/PlayerStart.h"

AStrangeTimeGameMode::AStrangeTimeGameMode()
{
	// Paths, not loaded classes: loading blueprints while the module starts up (before the
	// plugins' structs exist) breaks them, and the MetaHuman's retarget with them.
	Character = TSoftClassPtr<APawn>(FSoftObjectPath(TEXT("/Game/Blueprints/SandboxCharacter_CMC.SandboxCharacter_CMC_C")));
	Look = TSoftClassPtr<AActor>(FSoftObjectPath(TEXT("/Game/Characters/Neil/BP_Neil.BP_Neil_C")));
	PlayerControllerClass = AStrangeTimePlayerController::StaticClass();
}

void AStrangeTimeGameMode::InitGame(const FString& MapName, const FString& Options, FString& ErrorMessage)
{
	Super::InitGame(MapName, Options, ErrorMessage);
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
