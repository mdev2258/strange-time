#include "SwitchManager.h"

#include "StrangeTimeGameMode.h"
#include "ThirdPersonCamera.h"
#include "../StrangeTime.h"
#include "AIController.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"

namespace
{
	constexpr float SkyHeight = 8000.f;      // switch_manager.gd's 80 m
	constexpr float WhipSeconds = 0.32f;
	constexpr float SkyUpSeconds = 0.45f;
	constexpr float SkyDownSeconds = 0.45f;
	constexpr float PitchDown = -17.2f;      // camera_rig.gd's starting pitch, -0.3 rad
}

USwitchManager::USwitchManager()
{
	PrimaryComponentTick.bCanEverTick = true;
}

void USwitchManager::Start(APlayerController* InPC, const TArray<APawn*>& Who)
{
	PC = InPC;
	Characters.Reset();
	for (APawn* P : Who)
	{
		Characters.Add(P);
	}
	Active = 0;
	ResetBlackoutTimer();
}

AThirdPersonCamera* USwitchManager::Camera() const
{
	return PC.IsValid() ? Cast<AThirdPersonCamera>(PC->PlayerCameraManager) : nullptr;
}

void USwitchManager::Say(const TCHAR* Text, float Seconds)
{
	OnMessage.Broadcast(FText::FromString(Text), Seconds);
}

void USwitchManager::SwitchPressed()
{
	if (IsBusy() || Characters.Num() < 2 || !Camera())
	{
		return;
	}
	if (!bCanSwitch)
	{
		if (NagTimer <= 0.f)
		{
			NagTimer = 3.f;
			Say(TEXT("Not now."), 1.5f);
		}
		return;
	}
	if (Mode != ESwitchMode::Buddy && Mode != ESwitchMode::Sky)
	{
		if (NagTimer <= 0.f)
		{
			NagTimer = 4.f;
			Say(TEXT("There's nobody else."), 2.f);
		}
		return;
	}

	Target = (Active + 1) % Characters.Num();
	AThirdPersonCamera* Cam = Camera();
	APawn* Old = GetActive();
	APawn* New = Characters[Target].Get();
	if (!Old || !New)
	{
		return;
	}
	// In a car you share, nobody climbs about: you swap seats.
	if (AStrangeTimeGameMode* GM = Cast<AStrangeTimeGameMode>(GetOwner()); GM && GM->SwapSeats(Old, New))
	{
		Flash();
		Active = Target;
		OnSwitched.Broadcast(New, TEXT("whip"));
		return;
	}
	SetControls(false);
	Flash();
	if (Mode == ESwitchMode::Buddy)
	{
		// They're stood together: swing the camera across.
		const FMinimalViewInfo Here = Cam->LastPOV;
		Possess(Target);
		BeginPhase(EPhase::Whip, WhipSeconds, Here, Cam->Snap(PC->GetPawn()));
	}
	else
	{
		SkyFrom = Old->GetActorLocation();
		SkyTo = New->GetActorLocation();
		BeginPhase(EPhase::SkyUp, SkyUpSeconds, Cam->LastPOV, Aerial(SkyFrom));
	}
}

void USwitchManager::Blackout(int32 TargetIndex, int32 LoseMinutes)
{
	if (IsBusy() || Characters.Num() < 2 || !Camera())
	{
		return;
	}
	Target = TargetIndex >= 0 ? TargetIndex % Characters.Num() : (Active + 1) % Characters.Num();
	LostMinutes = LoseMinutes < 0 ? FMath::RandRange(47, 197) : LoseMinutes;
	SetControls(false);
	Camera()->StartCameraFade(0.f, 1.f, 0.35f, FLinearColor::Black, false, true);
	BeginPhase(EPhase::FadeOut, 0.35f, FMinimalViewInfo(), FMinimalViewInfo());
}

void USwitchManager::GlitchSwitch(int32 TargetIndex)
{
	if (IsBusy() || Characters.Num() < 2 || !Camera())
	{
		return;
	}
	Target = TargetIndex >= 0 ? TargetIndex % Characters.Num() : (Active + 1) % Characters.Num();
	APawn* New = Characters[Target].Get();
	if (!New || New == GetActive())
	{
		return;
	}
	Flash();
	if (Mode == ESwitchMode::Merged)
	{
		if (AStrangeTimeGameMode* GM = Cast<AStrangeTimeGameMode>(GetOwner()))
		{
			GM->TakeOver(New, GetActive());
		}
	}
	Possess(Target);
	Camera()->Snap(PC->GetPawn());
	OnSwitched.Broadcast(New, TEXT("glitch"));
}

void USwitchManager::BeginPhase(EPhase InPhase, float Seconds, const FMinimalViewInfo& InFrom, const FMinimalViewInfo& InTo)
{
	Phase = InPhase;
	PhaseTime = 0.f;
	PhaseLength = Seconds;
	From = InFrom;
	To = InTo;
	if (AThirdPersonCamera* Cam = Camera(); Cam && (InPhase == EPhase::Whip || InPhase == EPhase::SkyUp ||
		InPhase == EPhase::SkyPan || InPhase == EPhase::SkyDown))
	{
		Cam->OverridePOV = InFrom;
		Cam->bOverride = true;
	}
	static const TCHAR* Names[] = { TEXT("idle"), TEXT("whip"), TEXT("sky up"), TEXT("sky pan"), TEXT("sky down"),
		TEXT("fade out"), TEXT("dark"), TEXT("fade in") };
	UE_LOG(LogStrangeTime, Display, TEXT("Switch: %s for %.2f s, to character %d, from %s"), Names[static_cast<int32>(InPhase)],
		Seconds, Target, *InFrom.Location.ToCompactString());
}

void USwitchManager::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);
	NagTimer = FMath::Max(NagTimer - DeltaTime, 0.f);

	if (Phase == EPhase::Idle)
	{
		if (bBlackoutsEnabled && Mode != ESwitchMode::Solo && Characters.Num() >= 2)
		{
			BlackoutTimer -= DeltaTime;
			if (BlackoutTimer <= 0.f)
			{
				Blackout();
			}
		}
		return;
	}

	PhaseTime += DeltaTime;
	const float Alpha = PhaseLength > 0.f ? FMath::Clamp(PhaseTime / PhaseLength, 0.f, 1.f) : 1.f;
	if (AThirdPersonCamera* Cam = Camera(); Cam && Cam->bOverride)
	{
		// Expo in-out for the whip, sine for the sky cam: switch_manager.gd's curves.
		const float Eased = Phase == EPhase::Whip ? FMath::InterpEaseInOut(0.f, 1.f, Alpha, 5.f) : FMath::SmoothStep(0.f, 1.f, Alpha);
		Cam->OverridePOV = Blend(From, To, Eased);
	}
	if (Alpha >= 1.f)
	{
		EndPhase();
	}
}

void USwitchManager::EndPhase()
{
	AThirdPersonCamera* Cam = Camera();
	APawn* New = Characters.IsValidIndex(Target) ? Characters[Target].Get() : nullptr;
	if (!Cam || !New)
	{
		Phase = EPhase::Idle;
		SetControls(true);
		return;
	}
	switch (Phase)
	{
	case EPhase::Whip:
		Cam->bOverride = false;
		Phase = EPhase::Idle;
		SetControls(true);
		OnSwitched.Broadcast(New, TEXT("whip"));
		break;
	case EPhase::SkyUp:
	{
		const float PanSeconds = 0.55f + FMath::Clamp(FVector::Dist(SkyFrom, SkyTo) / 30000.f, 0.f, 0.6f);
		BeginPhase(EPhase::SkyPan, PanSeconds, Aerial(SkyFrom), Aerial(SkyTo));
		break;
	}
	case EPhase::SkyPan:
	{
		const FMinimalViewInfo Over = Aerial(SkyTo);
		Possess(Target);
		BeginPhase(EPhase::SkyDown, SkyDownSeconds, Over, Cam->Snap(PC->GetPawn()));
		break;
	}
	case EPhase::SkyDown:
		Cam->bOverride = false;
		Phase = EPhase::Idle;
		SetControls(true);
		OnSwitched.Broadcast(New, TEXT("manual"));
		break;
	case EPhase::FadeOut:
		if (Mode == ESwitchMode::Merged)
		{
			if (AStrangeTimeGameMode* GM = Cast<AStrangeTimeGameMode>(GetOwner()))
			{
				GM->TakeOver(New, GetActive());   // one body: he's wherever you were
			}
		}
		Possess(Target);
		Cam->Snap(PC->GetPawn());
		OnBlackout.Broadcast(LostMinutes);
		++BlackoutCount;
		BeginPhase(EPhase::Dark, 1.3f, FMinimalViewInfo(), FMinimalViewInfo());
		break;
	case EPhase::Dark:
		Cam->StartCameraFade(1.f, 0.f, 0.9f, FLinearColor::Black, false, false);
		BeginPhase(EPhase::FadeIn, 0.9f, FMinimalViewInfo(), FMinimalViewInfo());
		break;
	case EPhase::FadeIn:
		Phase = EPhase::Idle;
		SetControls(true);
		ResetBlackoutTimer();
		OnSwitched.Broadcast(New, TEXT("blackout"));
		break;
	default:
		Phase = EPhase::Idle;
		break;
	}
}

void USwitchManager::Possess(int32 Index)
{
	APawn* Old = GetActive();
	APawn* New = Characters[Index].Get();
	if (!PC.IsValid() || !New || New == Old)
	{
		return;
	}
	// The one we're leaving stands there on an AI controller, as the bench's walker does.
	if (AController* Brain = New->GetController(); Brain && Brain != PC.Get())
	{
		Brain->Destroy();
	}
	// If he's sitting in a car, the player takes the car.
	const AStrangeTimeGameMode* GM = Cast<AStrangeTimeGameMode>(GetOwner());
	APawn* Body = GM ? GM->BodyOf(New) : New;
	PC->Possess(Body);
	if (Old && !Old->GetController() && !(GM && (GM->IsSeated(Old) || GM->IsAbsent(Old))))
	{
		Old->AIControllerClass = AAIController::StaticClass();
		Old->SpawnDefaultController();
	}
	Active = Index;
	// Looking the way he's facing, a little down on him: camera_rig.gd's snap().
	PC->SetControlRotation(FRotator(PitchDown, Body->GetActorRotation().Yaw, 0.0));
}

void USwitchManager::Flash()
{
	if (AThirdPersonCamera* Cam = Camera())
	{
		Cam->StartCameraFade(0.5f, 0.f, 0.25f, FLinearColor::White, false, false);
	}
}

FMinimalViewInfo USwitchManager::Aerial(const FVector& Over) const
{
	FMinimalViewInfo View = Camera() ? Camera()->LastPOV : FMinimalViewInfo();
	View.Location = Over + FVector(0.0, 0.0, SkyHeight);
	View.Rotation = FRotator(-89.9, PC.IsValid() ? PC->GetControlRotation().Yaw : 0.0, 0.0);
	return View;
}

FMinimalViewInfo USwitchManager::Blend(const FMinimalViewInfo& A, const FMinimalViewInfo& B, float Alpha) const
{
	FMinimalViewInfo Out = A;
	Out.Location = FMath::Lerp(A.Location, B.Location, Alpha);
	Out.Rotation = FQuat::Slerp(A.Rotation.Quaternion(), B.Rotation.Quaternion(), Alpha).Rotator();
	Out.FOV = FMath::Lerp(A.FOV, B.FOV, Alpha);
	return Out;
}

void USwitchManager::SetControls(bool bOn)
{
	// The sample's character reads its own input; pulling it off the stack is what stops it.
	if (APawn* P = PC.IsValid() ? PC->GetPawn() : nullptr)   // the body he controls: a car, if he's in one
	{
		if (bOn)
		{
			P->EnableInput(PC.Get());
		}
		else
		{
			P->DisableInput(PC.Get());
		}
	}
}

void USwitchManager::ResetBlackoutTimer()
{
	const float Base = FMath::Max(150.f - BlackoutCount * 15.f, 45.f) * BlackoutScale;
	BlackoutTimer = FMath::RandRange(Base * 0.7f, Base * 1.2f);
}
