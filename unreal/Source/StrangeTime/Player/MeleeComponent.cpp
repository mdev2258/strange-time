#include "MeleeComponent.h"

#include "EngineUtils.h"
#include "../StrangeTime.h"
#include "Components/SkeletalMeshComponent.h"
#include "GameFramework/Character.h"
#include "Engine/SkeletalMesh.h"

bool UMeleeComponent::Punch()
{
	UWorld* World = GetWorld();
	AActor* Me = GetOwner();
	if (!World || !Me || World->GetTimeSeconds() < NextPunchTime)
	{
		return false;
	}
	NextPunchTime = World->GetTimeSeconds() + PunchCooldown;
	SwingStart = World->GetTimeSeconds();
	bRightArm = !bRightArm;

	const FVector Forward = Me->GetActorForwardVector().GetSafeNormal2D();
	// ponytail: scans every pawn per punch; fine for a street's worth of people, use an overlap if it ever isn't.
	for (TActorIterator<APawn> It(World); It; ++It)
	{
		UMeleeComponent* Target = *It != Me ? It->FindComponentByClass<UMeleeComponent>() : nullptr;
		if (!Target)
		{
			continue;
		}
		const FVector To = (It->GetActorLocation() - Me->GetActorLocation()) * FVector(1.0, 1.0, 0.0);
		const double D = To.Size();
		if (D < PunchRange && (D < 30.0 || FVector::DotProduct(Forward, To / D) > 0.35))
		{
			Target->TakeHit(PunchDamage, Forward);
			OnPunchLanded.Broadcast(*It);
		}
	}
	return true;
}

void UMeleeComponent::TakeHit(float Damage, FVector FromDir)
{
	Health = FMath::Max(Health - Damage, MinHealth);
	if (ACharacter* Character = Cast<ACharacter>(GetOwner()))
	{
		Character->LaunchCharacter(FromDir * 500.0 + FVector(0.0, 0.0, 200.0), true, true);
	}
	OnHurt.Broadcast(Damage);
	if (Health <= 0.f)
	{
		Health = MaxHealth;
		OnKnockedOut.Broadcast();
	}
}

void UMeleeComponent::BeginPlay()
{
	Super::BeginPlay();
	// The sample's own skeleton does the work, hidden under the MetaHuman, which copies its pose.
	if (const ACharacter* Character = Cast<ACharacter>(GetOwner()))
	{
		if (USkeletalMeshComponent* Mesh = Character->GetMesh())
		{
			SwingMesh = Mesh;
			PoseHook = Mesh->RegisterOnBoneTransformsFinalizedDelegate(FOnBoneTransformsFinalizedMultiCast::FDelegate::CreateUObject(this, &UMeleeComponent::SwingArm));
		}
	}
}

void UMeleeComponent::EndPlay(const EEndPlayReason::Type Reason)
{
	if (USkeletalMeshComponent* Mesh = SwingMesh.Get())
	{
		Mesh->UnregisterOnBoneTransformsFinalizedDelegate(PoseHook);
	}
	Super::EndPlay(Reason);
}

void UMeleeComponent::SwingArm()
{
	USkeletalMeshComponent* Mesh = SwingMesh.Get();
	const UWorld* World = GetWorld();
	const double T = World && SwingStart >= 0.0 ? World->GetTimeSeconds() - SwingStart : -1.0;
	if (!Mesh || !Mesh->GetSkeletalMeshAsset() || T < 0.0 || T > SwingTime)
	{
		return;
	}

	// Shoulder and elbow angles (degrees, positive lifts the arm / curls the forearm forward) at
	// the beats of the swing: hang, wind up, strike, hold, hang. Smoothed between.
	static const double Beats[5] = {0.0, 0.14, 0.26, 0.34, SwingTime};
	static const double Shoulder[5] = {0.0, -15.0, 80.0, 80.0, 0.0};
	static const double Elbow[5] = {0.0, 105.0, 8.0, 8.0, 0.0};
	int32 K = 0;
	while (K < 3 && T > Beats[K + 1])
	{
		++K;
	}
	const double A = FMath::SmoothStep(0.0, 1.0, (T - Beats[K]) / (Beats[K + 1] - Beats[K]));

	const FReferenceSkeleton& Ref = Mesh->GetSkeletalMeshAsset()->GetRefSkeleton();
	const int32 Upper = Ref.FindBoneIndex(bRightArm ? TEXT("upperarm_r") : TEXT("upperarm_l"));
	const int32 Lower = Ref.FindBoneIndex(bRightArm ? TEXT("lowerarm_r") : TEXT("lowerarm_l"));
	// The pose the MetaHuman copies is the read buffer (the editable one has just been flipped out of the way).
	TArray<FTransform>& CS = const_cast<TArray<FTransform>&>(Mesh->GetComponentSpaceTransforms());
	if (Upper == INDEX_NONE || Lower == INDEX_NONE || CS.Num() != Ref.GetNum())
	{
		UE_LOG(LogStrangeTime, Warning, TEXT("Punch: %s has no upperarm/lowerarm bones to swing (%d, %d; %d of %d bones)"), *GetNameSafe(GetOwner()), Upper, Lower, CS.Num(), Ref.GetNum());
		SwingStart = -1.0;
		return;
	}

	// "Right" in component space, from the shoulders themselves (whatever way the mesh is turned under the actor).
	const int32 RightArm = Ref.FindBoneIndex(TEXT("upperarm_r")), LeftArm = Ref.FindBoneIndex(TEXT("upperarm_l"));
	if (RightArm == INDEX_NONE || LeftArm == INDEX_NONE)
	{
		return;
	}
	const FVector Side = (CS[RightArm].GetLocation() - CS[LeftArm].GetLocation()).GetSafeNormal();
	// Rotate a bone and everything under it about a point. Bones are ordered parents first.
	auto Swing = [&](int32 Root, double Degrees)
	{
		const FVector Pivot = CS[Root].GetLocation();
		const FQuat Q(Side, -FMath::DegreesToRadians(Degrees));   // a turn about "right" by a negative angle lifts a hanging arm forward
		TBitArray<> Under(false, CS.Num());
		Under[Root] = true;
		for (int32 I = Root; I < CS.Num(); ++I)
		{
			const int32 Parent = Ref.GetParentIndex(I);
			if (Parent != INDEX_NONE && Under[Parent])
			{
				Under[I] = true;
			}
			if (Under[I])
			{
				CS[I].SetLocation(Pivot + Q.RotateVector(CS[I].GetLocation() - Pivot));
				CS[I].SetRotation(Q * CS[I].GetRotation());
			}
		}
	};
	// This can run more than once on a pose (and this buffer isn't rebuilt every time), so start the arm over
	// from the animation's local transforms each time rather than swinging what's already swung.
	const TArray<FTransform>& Local = Mesh->GetBoneSpaceTransforms();
	if (Local.Num() == CS.Num())
	{
		TBitArray<> Arm(false, CS.Num());
		Arm[Upper] = true;
		for (int32 I = Upper; I < CS.Num(); ++I)
		{
			const int32 Parent = Ref.GetParentIndex(I);
			Arm[I] = I == Upper || (Parent != INDEX_NONE && Arm[Parent]);
			if (Arm[I])
			{
				CS[I] = Local[I] * CS[Parent];
			}
		}
	}
	Swing(Upper, FMath::Lerp(Shoulder[K], Shoulder[K + 1], A));
	Swing(Lower, FMath::Lerp(Elbow[K], Elbow[K + 1], A));
}
