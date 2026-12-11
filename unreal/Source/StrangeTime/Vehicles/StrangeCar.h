#pragma once

#include "CoreMinimal.h"
#include "WheeledVehiclePawn.h"
#include "ChaosVehicleWheel.h"
#include "VehicleAnimationInstance.h"
#include "StrangeCar.generated.h"

/**
 * A car you can drive: Chaos wheeled vehicle on the Vehicle Variety Pack's hatchback (the same car
 * as the parked "hatch"), tuned against the Godot game's scripts/car.gd. Rear-wheel drive, because
 * it's funnier. Front is +X.
 *
 * Whoever drives calls SetInputs every frame; with a PlayerController in it and nobody calling
 * SetInputs, it reads the keyboard/pad itself (W/S or triggers, A/D or stick, Space or B handbrake).
 * With nobody in it, DriveRoute follows a line of points (traffic, the bench).
 */
UCLASS()
class STRANGETIME_API AStrangeCar : public AWheeledVehiclePawn
{
	GENERATED_BODY()

public:
	AStrangeCar();
	virtual void Tick(float DeltaSeconds) override;

	/** Forward speed it won't go past, cm/s, whoever's driving: Neil's 30 mph (1341), missions. 0 = only the car's own. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Driving")
	float SpeedCap = 0.f;

	/** Share of the engine the driver uses (car.gd's drive_power: Neil 0.6). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Driving")
	float Power = 1.f;

	/** Flat out, cm/s (car.gd's model_top_speed, 45 m/s). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Driving")
	float TopSpeed = 4500.f;

	/** Throttle -1 (brake, then reverse) .. 1, steering -1 (left) .. 1, handbrake. Call every frame. */
	UFUNCTION(BlueprintCallable, Category = "Driving")
	void SetInputs(float Throttle, float Steer, bool bHandbrake);

	/** Follow these world points at about Speed cm/s, slowing for bends, and stop at the end. Empty to stop. */
	UFUNCTION(BlueprintCallable, Category = "Driving")
	void DriveRoute(const TArray<FVector>& Points, float Speed);

	/** The driver's top speed, cm/s (Neil 1341, Kane 3400); 0 = none. Sets SpeedCap. */
	UFUNCTION(BlueprintCallable, Category = "Driving")
	void SetTopSpeed(float CmPerSecond) { SpeedCap = CmPerSecond; }

	/** A parked car anyone can nick. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Driving")
	bool bNickable = true;
	UFUNCTION(BlueprintPure, Category = "Driving")
	bool IsNickable() const { return bNickable; }

	/** Where the driver stands once he's out: by the driver's door (right-hand drive, so the car's right), facing along the car. */
	UFUNCTION(BlueprintPure, Category = "Driving")
	FTransform GetDriverExit() const;

	/** The game mode calls these when someone gets in and out (doors, engine, lights). */
	UFUNCTION(BlueprintNativeEvent, Category = "Driving")
	void OnEntered(APawn* Driver);
	UFUNCTION(BlueprintNativeEvent, Category = "Driving")
	void OnExited(APawn* Driver);

	/**
	 * Nicking. The nearest parked car (a hatch, saloon or coupe instance in the level) within Radius cm of At, or none.
	 * With OutAt it also says where that car is (its instance transform, heading along X).
	 */
	static bool FindParked(UWorld* World, const FVector& At, float Radius, FTransform* OutAt = nullptr);

	/**
	 * Swaps that parked car for a live one in the same paint, same spot, same heading, and returns it (null if
	 * none is near). Every nicked car becomes the hatchback for now, whatever it was parked as. The caller
	 * possesses it and calls OnEntered; idle live cars just sit on the handbrake.
	 */
	static AStrangeCar* NickNearest(UWorld* World, const FVector& At, float Radius = 400.f);

	/** cm/s, + forwards. */
	UFUNCTION(BlueprintPure, Category = "Driving")
	float GetForwardSpeed() const;

	UPROPERTY(VisibleAnywhere, Category = "Camera")
	TObjectPtr<class USpringArmComponent> Boom;
	UPROPERTY(VisibleAnywhere, Category = "Camera")
	TObjectPtr<class UCameraComponent> Camera;

	/** Skid marks and smoke when the tyres slide. */
	UPROPERTY(VisibleAnywhere, Category = "Tyres")
	TObjectPtr<class UStrangeTyreFx> TyreFx;

private:
	float InThrottle = 0.f, InSteer = 0.f;
	bool bInHandbrake = false, bInputsSet = false;
	TArray<FVector> Route;
	float RouteSpeed = 0.f;
	int32 RouteAt = 0;

	void ReadPlayerInput();
	void RouteInputs();
};

/** The front wheels: steer, brake most, no drive, no handbrake. */
UCLASS()
class STRANGETIME_API UStrangeCarFrontWheel : public UChaosVehicleWheel
{
	GENERATED_BODY()
public:
	UStrangeCarFrontWheel();
};

/** The rear wheels: driven, and the handbrake locks them. */
UCLASS()
class STRANGETIME_API UStrangeCarRearWheel : public UChaosVehicleWheel
{
	GENERATED_BODY()
public:
	UStrangeCarRearWheel();
};

/**
 * Spins, steers and drops the wheel bones to match the Chaos wheels, in C++: the pack's own anim
 * Blueprint is a UE4 PhysX one that no longer loads. Chaos's proxy works the offsets out each frame;
 * ours applies them to the reference pose (what the Wheel Controller anim node would do).
 */
UCLASS(transient)
class STRANGETIME_API UStrangeCarAnim : public UVehicleAnimationInstance   // Chaos casts to this
{
	GENERATED_BODY()
	virtual void NativeInitializeAnimation() override;
	virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override;
	virtual void DestroyAnimInstanceProxy(FAnimInstanceProxy* InProxy) override;
};
