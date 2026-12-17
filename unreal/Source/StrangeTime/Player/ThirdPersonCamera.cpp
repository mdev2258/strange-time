#include "ThirdPersonCamera.h"

#include "StrangeTimeGameMode.h"
#include "SwitchManager.h"
#include "Components/CapsuleComponent.h"
#include "Engine/GameViewportClient.h"
#include "Engine/LocalPlayer.h"
#include "Engine/World.h"
#include "GameFramework/Character.h"
#include "HeatStars.h"
#include "../UI/MapUI.h"
#include "../UI/Minimap.h"
#include "Engine/Engine.h"
#include "UnrealClient.h"

namespace
{
	constexpr float MinimapSize = 240.f;
	// camera_rig.gd's numbers, in centimetres and degrees.
	constexpr float FootLength = 420.f;
	constexpr float FootHeight = 160.f;
	constexpr float IndoorLength = 260.f;
	constexpr float IndoorHeight = 150.f;
	constexpr float CarLength = 650.f;    // in a car (camera_rig.gd CAR_LENGTH / CAR_HEIGHT)
	constexpr float CarHeight = 190.f;
	constexpr float CarPitch = -12.6f;    // -0.22 rad: it settles behind the car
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
	if (bOverride)
	{
		OutVT.POV = OverridePOV;
	}
	else if (Pawn)
	{
		OutVT.POV = Compute(Pawn, DeltaTime);
	}
	else
	{
		Super::UpdateViewTarget(OutVT, DeltaTime);
	}
}

FMinimalViewInfo AThirdPersonCamera::Snap(APawn* Pawn)
{
	Dist = -1.f;
	RoofCheck = 0.f;
	return Compute(Pawn, 0.f);
}

FMinimalViewInfo AThirdPersonCamera::Compute(APawn* Pawn, float DeltaTime)
{
	if (Pawn != LastPawn.Get())
	{
		// A new body: whoever the camera hid is in plain view again.
		const bool bWasHiding = bHidden;
		bHidden = false;
		if (APawn* Old = LastPawn.Get(); Old && bWasHiding)
		{
			TArray<AActor*> OldAttached;
			Old->GetAttachedActors(OldAttached, true, true);
			for (AActor* A : OldAttached)
			{
				A->SetActorHiddenInGame(false);
			}
		}
		LastPawn = Pawn;
	}
	UWorld* World = GetWorld();
	FCollisionQueryParams Ignore(TEXT("ThirdPersonCamera"), false, Pawn);
	TArray<AActor*> Attached;
	Pawn->GetAttachedActors(Attached, true, true);
	Ignore.AddIgnoredActors(Attached);

	const ACharacter* Character = Cast<ACharacter>(Pawn);
	const FVector Feet = Pawn->GetActorLocation() -
		FVector(0.0, 0.0, Character ? Character->GetCapsuleComponent()->GetScaledCapsuleHalfHeight() : 0.0);

	if (!Character)
	{
		// In a car: mouse look takes over, and when you leave it alone it drifts back behind (camera_rig.gd).
		float DX = 0.f, DY = 0.f;
		PCOwner->GetInputMouseDelta(DX, DY);
		const float Now = World->GetTimeSeconds();
		if (DX != 0.f || DY != 0.f)
		{
			LastLook = Now;
		}
		else if (Now - LastLook > 1.2f && Pawn->GetVelocity().SizeSquared() > 300.f * 300.f)
		{
			FRotator R = PCOwner->GetControlRotation();
			R.Yaw += FMath::FindDeltaAngleDegrees(R.Yaw, Pawn->GetActorRotation().Yaw) * (1.f - FMath::Exp(-2.5f * DeltaTime));
			R.Pitch = FMath::Lerp(FRotator::NormalizeAxis(R.Pitch), CarPitch, 1.f - FMath::Exp(-2.f * DeltaTime));
			PCOwner->SetControlRotation(R);
		}
	}

	RoofCheck -= DeltaTime;
	if (!Character)
	{
		SetIndoors(false);
	}
	else if (RoofCheck <= 0.f)
	{
		RoofCheck = 0.2f;
		SetIndoors(World->LineTraceTestByChannel(Feet + FVector(0.0, 0.0, 190.0), Feet + FVector(0.0, 0.0, 900.0),
			ECC_Camera, Ignore));
	}

	const FVector Goal = Feet + FVector(0.0, 0.0, !Character ? CarHeight : bIndoors ? IndoorHeight : FootHeight);
	Pivot = Dist < 0.f ? Goal : FMath::Lerp(Pivot, Goal, 1.f - FMath::Exp(-18.f * DeltaTime));
	const FRotator Rotation = PCOwner->GetControlRotation();
	const FVector Back = -Rotation.Vector();

	// Sweep a ball back from the pivot. Snap in to whatever's in the way, ease back out.
	const float Want = !Character ? CarLength : bIndoors ? IndoorLength : FootLength;
	float Free = Want;
	FHitResult Hit;
	if (World->SweepSingleByChannel(Hit, Pivot, Pivot + Back * Want, FQuat::Identity, ECC_Camera,
		FCollisionShape::MakeSphere(BallRadius), Ignore))
	{
		Free = FMath::Max(Want * Hit.Time - Margin, 5.f);
	}
	Dist = Free < Dist || Dist < 0.f ? Free : FMath::Lerp(Dist, Free, 1.f - FMath::Exp(-3.f * DeltaTime));
	HidePlayer(Pawn, Character && Dist < TooClose);

	FVector2D Size(16.0, 9.0);
	if (const ULocalPlayer* LP = PCOwner->GetLocalPlayer(); LP && LP->ViewportClient)
	{
		LP->ViewportClient->GetViewportSize(Size);
	}
	const double Aspect = Size.Y > 0.0 ? Size.X / Size.Y : 16.0 / 9.0;
	LastPOV.Location = Pivot + Back * Dist;
	LastPOV.Rotation = Rotation;
	LastPOV.FOV = FMath::RadiansToDegrees(2.0 * FMath::Atan(FMath::Tan(FMath::DegreesToRadians(VerticalFov / 2.0)) * Aspect));
	return LastPOV;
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

void AStrangeTimePlayerController::SetupInputComponent()
{
	Super::SetupInputComponent();
	InputComponent->BindKey(EKeys::Tab, IE_Pressed, this, &AStrangeTimePlayerController::OnSwitchPressed);
	InputComponent->BindKey(EKeys::E, IE_Pressed, this, &AStrangeTimePlayerController::OnInteractPressed);
	InputComponent->BindKey(EKeys::F, IE_Pressed, this, &AStrangeTimePlayerController::OnInteractPressed);
	InputComponent->BindKey(EKeys::LeftMouseButton, IE_Pressed, this, &AStrangeTimePlayerController::OnPunchPressed);
	InputComponent->BindKey(EKeys::M, IE_Pressed, this, &AStrangeTimePlayerController::OnMapPressed);
}

void AStrangeTimePlayerController::BeginPlay()
{
	Super::BeginPlay();
	const AStrangeTimeGameMode* GM = GetWorld()->GetAuthGameMode<AStrangeTimeGameMode>();
	if (IsLocalController() && (!GM || GM->bHud))
	{
		Minimap = CreateWidget<UMinimap>(this);
		Minimap->SetDesiredSizeInViewport(FVector2D(MinimapSize, MinimapSize));
		Minimap->AddToViewport();
		Stars = CreateWidget<UHeatStars>(this);
		Stars->SetDesiredSizeInViewport(FVector2D(UHeatStars::Width, UHeatStars::Height));
		Stars->AddToViewport();
	}
}

void AStrangeTimePlayerController::PlayerTick(float DeltaTime)
{
	Super::PlayerTick(DeltaTime);
	if (GetPawn() && !GetPawn()->IsA<ACharacter>() && !IsLookInputIgnored())
	{
		// The sample's character looks by itself; a car doesn't, so the mouse turns the camera.
		float DX = 0.f, DY = 0.f;
		GetInputMouseDelta(DX, DY);
		AddYawInput(DX * 0.07f);
		AddPitchInput(-DY * 0.07f);
	}
	if (Minimap && GEngine && GEngine->GameViewport && GEngine->GameViewport->Viewport)
	{
		// Bottom left, 24 px in. (Anchors set before AddToViewport are ignored, so place it by hand.)
		const float ViewY = GEngine->GameViewport->Viewport->GetSizeXY().Y;
		Minimap->SetPositionInViewport(FVector2D(24.0, ViewY - 24.0 - MinimapSize), false);
		Minimap->bDriving = GetPawn() && !GetPawn()->IsA<ACharacter>();
		if (Stars)
		{
			// Top right, the way the radar is bottom left.
			const float ViewX = GEngine->GameViewport->Viewport->GetSizeXY().X;
			Stars->SetPositionInViewport(FVector2D(ViewX - 24.0 - UHeatStars::Width, 24.0), false);
		}
	}
}

void AStrangeTimePlayerController::OnPunchPressed()
{
	if (AStrangeTimeGameMode* GM = GetWorld()->GetAuthGameMode<AStrangeTimeGameMode>())
	{
		GM->Punch(this);
	}
}

void AStrangeTimePlayerController::OnMapPressed()
{
	if (UMapUI* Maps = GetWorld()->GetSubsystem<UMapUI>())
	{
		Maps->ToggleBigMap();   // it pauses, and closes itself on Esc or M
	}
}

void AStrangeTimePlayerController::OnInteractPressed()
{
	if (AStrangeTimeGameMode* GM = GetWorld()->GetAuthGameMode<AStrangeTimeGameMode>())
	{
		GM->Interact(this);
	}
}

void AStrangeTimePlayerController::OnSwitchPressed()
{
	if (AStrangeTimeGameMode* GM = GetWorld()->GetAuthGameMode<AStrangeTimeGameMode>())
	{
		GM->Switcher->SwitchPressed();
	}
}
