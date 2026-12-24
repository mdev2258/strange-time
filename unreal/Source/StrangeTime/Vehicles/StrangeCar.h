#pragma once

#include "CoreMinimal.h"
#include "WheeledVehiclePawn.h"
#include "ChaosVehicleWheel.h"
#include "VehicleAnimationInstance.h"
#include "StrangeCar.generated.h"

/** The bodies: the Vehicle Variety Pack's rigs. The streets park only these, so a nicked car is the car that was parked. */
UENUM()
enum class EStrangeBody : uint8
{
	Hatch,    // SK_Hatchback: what everything is tuned against
	Sports,   // SK_SportsCar
	Suv,      // SK_SUV
	Pickup,   // SK_Pickup
};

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
	AStrangeCar(const FObjectInitializer& Init);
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

	EStrangeBody Body = EStrangeBody::Hatch;

	/** Where the driver stands once he's out: by the driver's door (right-hand drive, so the car's right), facing along the car. */
	UFUNCTION(BlueprintPure, Category = "Driving")
	FTransform GetDriverExit() const;

	/** The game mode calls these when someone gets in and out (doors, engine, lights). */
	UFUNCTION(BlueprintNativeEvent, Category = "Driving")
	void OnEntered(APawn* Driver);
	UFUNCTION(BlueprintNativeEvent, Category = "Driving")
	void OnExited(APawn* Driver);

	/**
	 * Nicking. The nearest parked car (a hatch, SUV, pickup or sports car instance in the level) within Radius cm of At, or none.
	 * With OutAt it also says where that car is (its instance transform, heading along X).
	 */
	static bool FindParked(UWorld* World, const FVector& At, float Radius, FTransform* OutAt = nullptr);

	/**
	 * Swaps that parked car for a live one in the same paint, same spot, same heading, and returns it (null if
	 * none is near). The caller possesses it and calls OnEntered; idle live cars just sit on the handbrake.
	 * The parked car becomes the same body (EStrangeBody).
	 */
	static AStrangeCar* NickNearest(UWorld* World, const FVector& At, float Radius = 400.f);

	/** At the level's start: ask for the shaders every car parked here will need once it's live. Keep Held. */
	static void PrecacheParked(UObject* Owner, TArray<TObjectPtr<UObject>>& Held);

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

protected:
	/** For the other bodies: their constructors pass theirs. */
	AStrangeCar(const FObjectInitializer& Init, EStrangeBody InBody);

private:
	float ExitSide = 140.f;      // cm from the middle to the driver's door
	float InThrottle = 0.f, InSteer = 0.f;
	bool bInHandbrake = false, bInputsSet = false;
	TArray<FVector> Route;
	float RouteSpeed = 0.f;
	int32 RouteAt = 0;

	void ReadPlayerInput();
	void RouteInputs();
};

/**
 * The wheels: Chaos reads a wheel class's defaults, so each body has its own front and rear (radius and
 * brakes follow the body's wheels; see StrangeCar.cpp). The hatch's are the ones car.gd was tuned on.
 */
UCLASS(Abstract)
class STRANGETIME_API UStrangeCarWheel : public UChaosVehicleWheel
{
	GENERATED_BODY()
public:
	/** Front: steers, brakes most, no drive. Rear: driven, the handbrake locks it. */
	void Setup(EStrangeBody Body, bool bFront);
};

UCLASS()
class STRANGETIME_API UStrangeCarFrontWheel : public UStrangeCarWheel
{
	GENERATED_BODY()
public:
	UStrangeCarFrontWheel() { Setup(EStrangeBody::Hatch, true); }
};
UCLASS()
class STRANGETIME_API UStrangeCarRearWheel : public UStrangeCarWheel
{
	GENERATED_BODY()
public:
	UStrangeCarRearWheel() { Setup(EStrangeBody::Hatch, false); }
};
UCLASS()
class STRANGETIME_API UStrangeSportsFrontWheel : public UStrangeCarWheel
{
	GENERATED_BODY()
public:
	UStrangeSportsFrontWheel() { Setup(EStrangeBody::Sports, true); }
};
UCLASS()
class STRANGETIME_API UStrangeSportsRearWheel : public UStrangeCarWheel
{
	GENERATED_BODY()
public:
	UStrangeSportsRearWheel() { Setup(EStrangeBody::Sports, false); }
};
UCLASS()
class STRANGETIME_API UStrangeSuvFrontWheel : public UStrangeCarWheel
{
	GENERATED_BODY()
public:
	UStrangeSuvFrontWheel() { Setup(EStrangeBody::Suv, true); }
};
UCLASS()
class STRANGETIME_API UStrangeSuvRearWheel : public UStrangeCarWheel
{
	GENERATED_BODY()
public:
	UStrangeSuvRearWheel() { Setup(EStrangeBody::Suv, false); }
};
UCLASS()
class STRANGETIME_API UStrangePickupFrontWheel : public UStrangeCarWheel
{
	GENERATED_BODY()
public:
	UStrangePickupFrontWheel() { Setup(EStrangeBody::Pickup, true); }
};
UCLASS()
class STRANGETIME_API UStrangePickupRearWheel : public UStrangeCarWheel
{
	GENERATED_BODY()
public:
	UStrangePickupRearWheel() { Setup(EStrangeBody::Pickup, false); }
};

/** The other bodies: same car, same physics model, scaled to the body; nothing hand-tuned. */
UCLASS()
class STRANGETIME_API AStrangeCarSports : public AStrangeCar
{
	GENERATED_BODY()
public:
	AStrangeCarSports(const FObjectInitializer& Init) : AStrangeCar(Init, EStrangeBody::Sports) {}
};
UCLASS()
class STRANGETIME_API AStrangeCarSuv : public AStrangeCar
{
	GENERATED_BODY()
public:
	AStrangeCarSuv(const FObjectInitializer& Init) : AStrangeCar(Init, EStrangeBody::Suv) {}
};
UCLASS()
class STRANGETIME_API AStrangeCarPickup : public AStrangeCar
{
	GENERATED_BODY()
public:
	AStrangeCarPickup(const FObjectInitializer& Init) : AStrangeCar(Init, EStrangeBody::Pickup) {}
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
