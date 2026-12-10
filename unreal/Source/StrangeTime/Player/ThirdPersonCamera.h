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
 * (spring arm, Gameplay Camera) are ignored.
 */
UCLASS()
class STRANGETIME_API AThirdPersonCamera : public APlayerCameraManager
{
	GENERATED_BODY()

public:
	AThirdPersonCamera();

protected:
	virtual void UpdateViewTarget(FTViewTarget& OutVT, float DeltaTime) override;

private:
	void SetIndoors(bool bOn);
	void HidePlayer(APawn* Pawn, bool bHide);

	FVector Pivot = FVector::ZeroVector;
	float Dist = -1.f;           // how far back the camera actually is (smoothed); < 0 before the first frame
	float RoofCheck = 0.f;
	bool bIndoors = false;
	bool bHidden = false;
};

/** The player's controller: only here to use AThirdPersonCamera. */
UCLASS()
class STRANGETIME_API AStrangeTimePlayerController : public APlayerController
{
	GENERATED_BODY()

public:
	AStrangeTimePlayerController();
};
