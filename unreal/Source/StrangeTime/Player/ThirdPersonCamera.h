#pragma once

#include "CoreMinimal.h"
#include "Camera/PlayerCameraManager.h"
#include "GameFramework/PlayerController.h"
#include "ThirdPersonCamera.generated.h"

/**
 * The third-person camera, after the Godot game's scripts/camera_rig.gd: a pivot 1.6 m over the
 * player's feet (eased after him), the controller's rotation (the sample's mouse/stick look), and
 * a 4.2 m arm swept with a ball so it doesn't go through walls: it snaps in when something gets
 * in the way and eases back out. Indoors (anything solid within 9 m overhead) the arm is shorter
 * and lower, and the pitch range narrower. Forced right up against him, he vanishes.
 *
 * It works the pose out itself from the possessed pawn, so the sample character's own cameras
 * (spring arm, Gameplay Camera) are ignored. USwitchManager can take the view over (bOverride)
 * for the whip-pan and the sky cam.
 */
UCLASS()
class STRANGETIME_API AThirdPersonCamera : public APlayerCameraManager
{
	GENERATED_BODY()

public:
	AThirdPersonCamera();

	/** While set, the view is OverridePOV and nothing else. */
	bool bOverride = false;
	FMinimalViewInfo OverridePOV;

	/** The last pose worked out for the pawn (what OverridePOV is tweened from and to). */
	FMinimalViewInfo LastPOV;

	/** Jumps straight to where the camera belongs behind Pawn, no easing, and returns that pose. */
	FMinimalViewInfo Snap(APawn* Pawn);

protected:
	virtual void UpdateViewTarget(FTViewTarget& OutVT, float DeltaTime) override;

private:
	FMinimalViewInfo Compute(APawn* Pawn, float DeltaTime);
	void SetIndoors(bool bOn);
	void HidePlayer(APawn* Pawn, bool bHide);

	FVector Pivot = FVector::ZeroVector;
	float Dist = -1.f;           // how far back the camera actually is (smoothed); < 0 before the first frame
	float RoofCheck = 0.f;
	float LastLook = -10.f;      // when the mouse last moved, in a car
	bool bIndoors = false;
	bool bHidden = false;
	TWeakObjectPtr<APawn> LastPawn;
};

/** The player's controller: only here to use AThirdPersonCamera, and to press Tab. */
UCLASS()
class STRANGETIME_API AStrangeTimePlayerController : public APlayerController
{
	GENERATED_BODY()

public:
	AStrangeTimePlayerController();

	/** The HUD: the radar, bottom left. Zoomed out while the player's in a car. */
	UPROPERTY(Transient)
	TObjectPtr<class UMinimap> Minimap;
	UPROPERTY(Transient)
	TObjectPtr<class UHeatStars> Stars;

protected:
	virtual void SetupInputComponent() override;
	virtual void BeginPlay() override;
	virtual void PlayerTick(float DeltaTime) override;

private:
	void OnSwitchPressed();
	void OnInteractPressed();
	void OnMapPressed();
	void OnPunchPressed();
};
