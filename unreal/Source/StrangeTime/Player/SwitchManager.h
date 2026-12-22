#pragma once

#include "CoreMinimal.h"
#include "Camera/CameraTypes.h"
#include "Components/ActorComponent.h"
#include "SwitchManager.generated.h"

class APlayerController;
class AThirdPersonCamera;

/** How Tab works as the story goes on (scripts/switch_manager.gd). */
UENUM(BlueprintType)
enum class ESwitchMode : uint8
{
	Buddy,    // Act 1: they stand side by side, Tab is a quick whip-pan across
	Sky,      // Acts 2-3: GTA's sky cam. Pull up, pan across town, drop down on the other one
	Merged,   // Act 4: one body. Tab does nothing; the other comes back in a blackout, exactly where you were
	Solo,     // Tab does nothing and there's nobody to black out into
};

/** `How` is "whip", "manual" (the sky cam) or "blackout". */
DECLARE_DYNAMIC_MULTICAST_DELEGATE_TwoParams(FOnSwitched, APawn*, Who, FName, How);
/** The HUD moves its clock on by this many minutes and says "You lost 2h 05m." */
DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FOnBlackout, int32, LostMinutes);
/** "Not now." / "There's nobody else.": for the HUD to show. */
DECLARE_DYNAMIC_MULTICAST_DELEGATE_TwoParams(FOnSwitchMessage, FText, Text, float, Seconds);

/**
 * Character switching: the Godot game's switch_manager.gd. Whip-pan (0.32 s across), the sky
 * cam (up 80 m, pan across town, drop on the other one), and blackouts (cut to black, wake up
 * as the other one hours later, more often each time). Lives on the game mode; the player
 * controller's Tab calls SwitchPressed. The camera is AThirdPersonCamera's override and the
 * black is the camera manager's own fade, so there's no widget.
 *
 * In a car you share, Tab swaps seats. In Merged the blackout brings the other one back where you stand (or sit).
 * Not done yet: show_scene (Act 3), the HUD glitch on glitch_switch, and the buddy follow.
 */
UCLASS(ClassGroup = "Strange Time")
class STRANGETIME_API USwitchManager : public UActorComponent
{
	GENERATED_BODY()

public:
	USwitchManager();

	/** The characters, the first of which PC already possesses. The rest should have an AI controller. */
	void Start(APlayerController* InPC, const TArray<APawn*>& Who);

	/** Tab. */
	void SwitchPressed();

	/** A snap with no fade, for the Act 3/4 tug of war: one frame you're one, then the other. */
	void GlitchSwitch(int32 TargetIndex = -1);

	/** The other one (of two). */
	APawn* GetOther() const { return Characters.Num() > 1 && Characters.IsValidIndex(Active) ? Characters[(Active + 1) % Characters.Num()].Get() : nullptr; }

	/** Involuntary switch. Pass an index to force who you wake up as, and minutes to lose (else 47-197). */
	void Blackout(int32 TargetIndex = -1, int32 LoseMinutes = -1);

	APawn* GetActive() const { return Characters.IsValidIndex(Active) ? Characters[Active].Get() : nullptr; }
	bool IsBusy() const { return Phase != EPhase::Idle; }

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Switching")
	ESwitchMode Mode = ESwitchMode::Sky;

	/** Missions turn Tab off for a bit. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Switching")
	bool bCanSwitch = true;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Switching")
	bool bBlackoutsEnabled = false;

	UPROPERTY(BlueprintReadWrite, Category = "Switching")
	int32 BlackoutCount = 0;

	/** Act 4: they come quicker (a multiplier on the gap between them). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Switching")
	float BlackoutScale = 1.f;

	UPROPERTY(BlueprintAssignable)
	FOnSwitched OnSwitched;

	UPROPERTY(BlueprintAssignable)
	FOnBlackout OnBlackout;

	UPROPERTY(BlueprintAssignable)
	FOnSwitchMessage OnMessage;

	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

private:
	enum class EPhase : uint8 { Idle, Whip, SkyUp, SkyPan, SkyDown, FadeOut, Dark, FadeIn };

	void BeginPhase(EPhase InPhase, float Seconds, const FMinimalViewInfo& InFrom, const FMinimalViewInfo& InTo);
	void EndPhase();
	void Possess(int32 Index);
	void Flash();
	void Say(const TCHAR* Text, float Seconds);
	FMinimalViewInfo Aerial(const FVector& Over) const;
	FMinimalViewInfo Blend(const FMinimalViewInfo& A, const FMinimalViewInfo& B, float Alpha) const;
	AThirdPersonCamera* Camera() const;
	void SetControls(bool bOn);
	void ResetBlackoutTimer();

	TWeakObjectPtr<APlayerController> PC;
	TArray<TWeakObjectPtr<APawn>> Characters;
	int32 Active = 0;
	int32 Target = 0;            // who we're switching to
	EPhase Phase = EPhase::Idle;
	float PhaseTime = 0.f;
	float PhaseLength = 0.f;
	FMinimalViewInfo From, To;
	FVector SkyFrom = FVector::ZeroVector, SkyTo = FVector::ZeroVector;
	int32 LostMinutes = 0;
	float BlackoutTimer = 0.f;
	float NagTimer = 0.f;
};
