#include "ThirdPersonCamera.h"

#include "Components/CapsuleComponent.h"
#include "Engine/GameViewportClient.h"
#include "Engine/LocalPlayer.h"
#include "Engine/World.h"
#include "GameFramework/Character.h"

namespace
{
	// camera_rig.gd's numbers, in centimetres and degrees.
	constexpr float FootLength = 420.f;
	constexpr float FootHeight = 160.f;
	constexpr float IndoorLength = 260.f;
	constexpr float IndoorHeight = 150.f;
	constexpr float TooClose = 75.f;
	constexpr float Margin = 20.f;
	constexpr float BallRadius = 25.f;
	constexpr float VerticalFov = 70.f;   // Godot's fov is vertical; Unreal's is horizontal
}

AThirdPersonCamera::AThirdPersonCamera()
{
	ViewPitchMin = -68.75f;   // -1.2 rad
	ViewPitchMax = 25.8f;     // 0.45 rad
}

void AThirdPersonCamera::UpdateViewTarget(FTViewTarget& OutVT, float DeltaTime)
{
	APawn* Pawn = PCOwner ? PCOwner->GetPawn() : nullptr;
	if (!Pawn)
	{
		Super::UpdateViewTarget(OutVT, DeltaTime);
		return;
	}
	UWorld* World = GetWorld();
	FCollisionQueryParams Ignore(TEXT("ThirdPersonCamera"), false, Pawn);
	TArray<AActor*> Attached;
	Pawn->GetAttachedActors(Attached, true, true);
	Ignore.AddIgnoredActors(Attached);

	const ACharacter* Character = Cast<ACharacter>(Pawn);
	const FVector Feet = Pawn->GetActorLocation() -
		FVector(0.0, 0.0, Character ? Character->GetCapsuleComponent()->GetScaledCapsuleHalfHeight() : 0.0);

	RoofCheck -= DeltaTime;
	if (RoofCheck <= 0.f)
	{
		RoofCheck = 0.2f;
		SetIndoors(World->LineTraceTestByChannel(Feet + FVector(0.0, 0.0, 190.0), Feet + FVector(0.0, 0.0, 900.0),
			ECC_Camera, Ignore));
	}

	const FVector Goal = Feet + FVector(0.0, 0.0, bIndoors ? IndoorHeight : FootHeight);
	Pivot = Dist < 0.f ? Goal : FMath::Lerp(Pivot, Goal, 1.f - FMath::Exp(-18.f * DeltaTime));
	const FRotator Rotation = PCOwner->GetControlRotation();
	const FVector Back = -Rotation.Vector();

	// Sweep a ball back from the pivot. Snap in to whatever's in the way, ease back out.
	const float Want = bIndoors ? IndoorLength : FootLength;
	float Free = Want;
	FHitResult Hit;
	if (World->SweepSingleByChannel(Hit, Pivot, Pivot + Back * Want, FQuat::Identity, ECC_Camera,
		FCollisionShape::MakeSphere(BallRadius), Ignore))
	{
		Free = FMath::Max(Want * Hit.Time - Margin, 5.f);
	}
	Dist = Free < Dist || Dist < 0.f ? Free : FMath::Lerp(Dist, Free, 1.f - FMath::Exp(-3.f * DeltaTime));
	HidePlayer(Pawn, Dist < TooClose);

	FVector2D Size(16.0, 9.0);
	if (const ULocalPlayer* LP = PCOwner->GetLocalPlayer(); LP && LP->ViewportClient)
	{
		LP->ViewportClient->GetViewportSize(Size);
	}
	const double Aspect = Size.Y > 0.0 ? Size.X / Size.Y : 16.0 / 9.0;
	OutVT.POV.Location = Pivot + Back * Dist;
	OutVT.POV.Rotation = Rotation;
	OutVT.POV.FOV = FMath::RadiansToDegrees(2.0 * FMath::Atan(FMath::Tan(FMath::DegreesToRadians(VerticalFov / 2.0)) * Aspect));
}

void AThirdPersonCamera::SetIndoors(bool bOn)
{
	bIndoors = bOn;
	ViewPitchMin = bOn ? -43.f : -68.75f;   // -0.75 / -1.2 rad
	ViewPitchMax = bOn ? 17.2f : 25.8f;     // 0.3 / 0.45 rad
}

void AThirdPersonCamera::HidePlayer(APawn* Pawn, bool bHide)
{
	if (bHide == bHidden)
	{
		return;
	}
	bHidden = bHide;
	TArray<AActor*> Attached;
	Pawn->GetAttachedActors(Attached, true, true);
	for (AActor* A : Attached)
	{
		A->SetActorHiddenInGame(bHide);
	}
}

AStrangeTimePlayerController::AStrangeTimePlayerController()
{
	PlayerCameraManagerClass = AThirdPersonCamera::StaticClass();
}
