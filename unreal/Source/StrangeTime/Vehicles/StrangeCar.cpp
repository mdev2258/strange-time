#include "StrangeCar.h"
#include "TyreFx.h"

#include "Camera/CameraComponent.h"
#include "ChaosWheeledVehicleMovementComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/SpringArmComponent.h"
#include "InputCoreTypes.h"
#include "UObject/ConstructorHelpers.h"
#include "../StrangeTime.h"
#include "Animation/AnimInstanceProxy.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInterface.h"
#include "UObject/UObjectIterator.h"

// The numbers below are car.gd's, turned into Chaos's terms (tools/cars/cargd_ref.py prints what
// car.gd does in a straight line; the PR that tuned this has the two side by side).
namespace Tune
{
	constexpr float Mass = 1100.f;             // kg
	constexpr float WheelRadius = 27.f;        // cm: the hatchback's wheel bones sit 27 cm off the ground
	constexpr float WheelWidth = 22.f;
	constexpr float SteerLock = 34.f;          // degrees at walking pace (car.gd lock_slow 0.6 rad)
	constexpr float SteerLockFast = 0.142f;    // share of the lock left at 85 mph (car.gd: lock_fast 0.085 rad)
	constexpr float SpringRateFront = 109.f;    // measured: sits the front wheels at the model's rest height (the hatch is front-heavy,
	constexpr float SpringRateRear = 95.f;    // so the rate follows the sprung mass: about the same ride frequency, like car.gd)
	constexpr float Grip = 1.15f;              // car.gd grip
	constexpr float BrakeTorqueFront = 870.f;  // Nm: 1 g, 62% on the front (brake_g, brake_front)
	constexpr float BrakeTorqueRear = 540.f;
}

AStrangeCar::AStrangeCar()
{
	PrimaryActorTick.bCanEverTick = true;

	static ConstructorHelpers::FObjectFinder<USkeletalMesh> Body(TEXT("/Game/VehicleVarietyPack/Skeletons/SK_Hatchback.SK_Hatchback"));
	USkeletalMeshComponent* M = GetMesh();
	if (Body.Succeeded())
	{
		M->SetSkeletalMesh(Body.Object);
	}
	M->SetAnimInstanceClass(UStrangeCarAnim::StaticClass());
	M->BodyInstance.bSimulatePhysics = true;

	UChaosWheeledVehicleMovementComponent* V = CastChecked<UChaosWheeledVehicleMovementComponent>(GetVehicleMovement());
	V->Mass = Tune::Mass;
	V->ChassisWidth = 180.f;
	V->ChassisHeight = 150.f;
	V->DragCoefficient = 0.25f;                // 0.5 rho Cd A = car.gd's drag, 0.42 N per (m/s)^2
	V->DownforceCoefficient = 0.5f;
	// The mesh's own COM came out 17 cm behind the midpoint and 69 cm up (car.gd: hub height, 35 cm): it spun at
	// full lock. A hatch is about 55/45 front-heavy and carries its weight low.
	V->SetRequiresControllerForInputs(false);   // traffic and the bench drive it with nobody in it
	V->bEnableCenterOfMassOverride = true;
	V->CenterOfMassOverride = FVector(8.f, 0.f, 38.f);

	V->WheelSetups.SetNum(4);
	const TCHAR* Bones[] = {TEXT("Wheel_Front_Left"), TEXT("Wheel_Front_Right"), TEXT("Wheel_Rear_Left"), TEXT("Wheel_Rear_Right")};
	for (int32 I = 0; I < 4; ++I)
	{
		V->WheelSetups[I].BoneName = Bones[I];
		V->WheelSetups[I].WheelClass = I < 2 ? UStrangeCarFrontWheel::StaticClass() : UStrangeCarRearWheel::StaticClass();
	}

	// Engine: car.gd launches at 5.2 m/s^2 (grip-limited) and is power-limited past 12 m/s, which is
	// 69 kW. Chaos loses more to its drivetrain, so 212 Nm flat to 3300 rpm (measured: car.gd's 0-60), constant power after.
	V->EngineSetup.MaxTorque = 212.f;
	V->EngineSetup.MaxRPM = 6500.f;
	FRichCurve* Torque = V->EngineSetup.TorqueCurve.GetRichCurve();
	Torque->Reset();
	Torque->AddKey(0.f, 0.8f);
	Torque->AddKey(1000.f, 1.f);
	Torque->AddKey(3300.f, 1.f);
	Torque->AddKey(4800.f, 0.69f);
	Torque->AddKey(6500.f, 0.51f);
	V->DifferentialSetup.DifferentialType = EVehicleDifferential::RearWheelDrive;
	V->TransmissionSetup.bUseAutomaticGears = true;
	V->TransmissionSetup.FinalRatio = 3.0f;
	V->TransmissionSetup.ForwardGearRatios = {3.2f, 2.1f, 1.5f, 1.15f, 0.92f};
	V->TransmissionSetup.ChangeUpRPM = 6000.f;
	V->TransmissionSetup.ChangeDownRPM = 2500.f;

	V->SteeringSetup.SteeringType = ESteeringType::AngleRatio;
	FRichCurve* Steer = V->SteeringSetup.SteeringCurve.GetRichCurve();
	Steer->Reset();
	Steer->AddKey(0.f, 1.f);                   // share of the lock, by mph
	Steer->AddKey(85.f, Tune::SteerLockFast);

	Boom = CreateDefaultSubobject<USpringArmComponent>(TEXT("Boom"));
	Boom->SetupAttachment(M);
	Boom->SetRelativeLocation(FVector(0.f, 0.f, 120.f));
	Boom->SetRelativeRotation(FRotator(-12.f, 0.f, 0.f));
	Boom->TargetArmLength = 650.f;
	Boom->bEnableCameraRotationLag = true;
	Boom->CameraRotationLagSpeed = 6.f;
	Boom->bDoCollisionTest = true;
	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	Camera->SetupAttachment(Boom);
	TyreFx = CreateDefaultSubobject<UStrangeTyreFx>(TEXT("TyreFx"));
}

void AStrangeCar::SetInputs(float Throttle, float Steer, bool bHandbrake)
{
	InThrottle = FMath::Clamp(Throttle, -1.f, 1.f);
	InSteer = FMath::Clamp(Steer, -1.f, 1.f);
	bInHandbrake = bHandbrake;
	bInputsSet = true;
}

void AStrangeCar::DriveRoute(const TArray<FVector>& Points, float Speed)
{
	Route = Points;
	RouteSpeed = Speed;
	RouteAt = 0;
}

FTransform AStrangeCar::GetDriverExit() const
{
	// ponytail: a fixed spot beside the door; check for a wall or a parked car there when step 2 needs it.
	return FTransform(GetActorRotation(), GetActorTransform().TransformPosition(FVector(20.f, 140.f, 20.f)));
}

void AStrangeCar::OnEntered_Implementation(APawn* Driver)
{
	bNickable = false;
}

void AStrangeCar::OnExited_Implementation(APawn* Driver)
{
	bNickable = true;       // left on the kerb, anyone can have it
}

namespace
{
	/** Which way the parked car's mesh faces, as degrees from its local X (build_area.py places it at yaw - face); -1 = not one we swap. */
	float FaceOf(const UStaticMesh* M)
	{
		const FString N = M ? M->GetName() : FString();
		if (N == TEXT("SM_Hatchback"))
		{
			return 0.f;
		}
		if (N == TEXT("generic_sedan_car") || N == TEXT("generic_sport_coupe_car"))
		{
			return 90.f;
		}
		return -1.f;    // vans: a body and four wheels in six components; not yet
	}

	struct FParkedCar
	{
		UInstancedStaticMeshComponent* Comp = nullptr;
		int32 Index = INDEX_NONE;
		FTransform At;
		float Face = 0.f;
		float Dist = TNumericLimits<float>::Max();
	};

	FParkedCar NearestParked(UWorld* World, const FVector& At, float Radius)
	{
		FParkedCar Best;
		// ponytail: a scan of every instance, ~1000 of them: fine on a keypress, index it if it ever runs per frame.
		for (TObjectIterator<UInstancedStaticMeshComponent> It; It; ++It)
		{
			const float Face = FaceOf(It->GetStaticMesh());
			if (Face < 0.f || It->GetWorld() != World)
			{
				continue;
			}
			for (int32 I = 0; I < It->GetInstanceCount(); ++I)
			{
				FTransform T;
				if (It->GetInstanceTransform(I, T, true))
				{
					const float D = FVector::Dist2D(T.GetLocation(), At);
					if (D < Radius && D < Best.Dist)
					{
						Best.Comp = *It;
						Best.Index = I;
						Best.At = T;
						Best.Face = Face;
						Best.Dist = D;
					}
				}
			}
		}
		return Best;
	}
}

bool AStrangeCar::FindParked(UWorld* World, const FVector& At, float Radius, FTransform* OutAt)
{
	const FParkedCar P = NearestParked(World, At, Radius);
	if (OutAt && P.Comp)
	{
		*OutAt = FTransform(FRotator(0.f, P.At.Rotator().Yaw + P.Face, 0.f), P.At.GetLocation());
	}
	return P.Comp != nullptr;
}

AStrangeCar* AStrangeCar::NickNearest(UWorld* World, const FVector& At, float Radius)
{
	const FParkedCar P = NearestParked(World, At, Radius);
	if (!P.Comp)
	{
		return nullptr;
	}
	// The paint is whichever of the parked car's materials is a car paint (M_carpaint_0..7).
	UMaterialInterface* Paint = nullptr;
	for (int32 M = 0; M < P.Comp->GetNumMaterials() && !Paint; ++M)
	{
		UMaterialInterface* Mat = P.Comp->GetMaterial(M);
		if (Mat && Mat->GetName().Contains(TEXT("carpaint")))
		{
			Paint = Mat;
		}
	}
	const FRotator Heading(0.f, P.At.Rotator().Yaw + P.Face, 0.f);
	const FVector Where = P.At.GetLocation() + FVector(0.f, 0.f, 15.f);    // it settles onto its springs
	P.Comp->RemoveInstance(P.Index);                                      // first, so it doesn't spawn inside its own ghost
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	AStrangeCar* Car = World->SpawnActor<AStrangeCar>(Where, Heading, Params);
	UE_LOG(LogStrangeTime, Display, TEXT("Nick: %s instance %d of %s, paint %s"), *GetNameSafe(Car), P.Index, *GetNameSafe(P.Comp->GetStaticMesh()), *GetNameSafe(Paint));
	if (Car && Paint)
	{
		Car->GetMesh()->SetMaterialByName(TEXT("M_Hatchback_BODY"), Paint);
	}
	return Car;
}

float AStrangeCar::GetForwardSpeed() const
{
	return GetVehicleMovement()->GetForwardSpeed();
}

void AStrangeCar::ReadPlayerInput()
{
	const APlayerController* PC = Cast<APlayerController>(GetController());
	if (!PC)
	{
		InThrottle = InSteer = 0.f;     // nobody in it: handbrake on
		bInHandbrake = true;
		return;
	}
	auto Key = [PC](const FKey& K) { return PC->IsInputKeyDown(K) ? 1.f : 0.f; };
	const float Pad = PC->GetInputAnalogKeyState(EKeys::Gamepad_RightTriggerAxis) - PC->GetInputAnalogKeyState(EKeys::Gamepad_LeftTriggerAxis);
	InThrottle = FMath::Clamp(Key(EKeys::W) + Key(EKeys::Up) - Key(EKeys::S) - Key(EKeys::Down) + Pad, -1.f, 1.f);
	InSteer = FMath::Clamp(Key(EKeys::D) + Key(EKeys::Right) - Key(EKeys::A) - Key(EKeys::Left)
		+ PC->GetInputAnalogKeyState(EKeys::Gamepad_LeftX), -1.f, 1.f);
	bInHandbrake = PC->IsInputKeyDown(EKeys::SpaceBar) || PC->IsInputKeyDown(EKeys::Gamepad_FaceButton_Right);
}

void AStrangeCar::RouteInputs()
{
	const FVector Here = GetActorLocation();
	const float V = GetForwardSpeed();
	// The point it's heading for: past every route point it's already close to.
	while (RouteAt < Route.Num() - 1 && FVector::Dist2D(Here, Route[RouteAt]) < FMath::Max(500.f, V * 0.6f))
	{
		++RouteAt;
	}
	const FVector Local = GetActorTransform().InverseTransformPosition(Route[RouteAt]);
	const float Angle = FMath::Atan2(Local.Y, FMath::Max(Local.X, 1.f));      // + = to the right
	const bool bEnd = RouteAt == Route.Num() - 1 && FVector::Dist2D(Here, Route.Last()) < 800.f;
	const float Want = bEnd ? 0.f : RouteSpeed * FMath::Clamp(1.f - FMath::Abs(Angle), 0.35f, 1.f);
	InThrottle = FMath::Clamp((Want - V) / 300.f, -1.f, 1.f);
	InSteer = FMath::Clamp(Angle / FMath::DegreesToRadians(Tune::SteerLock), -1.f, 1.f);
	bInHandbrake = bEnd && V < 50.f;
}

void AStrangeCar::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!bInputsSet)
	{
		if (Route.Num() > 0)
		{
			RouteInputs();
		}
		else
		{
			ReadPlayerInput();
		}
	}
	bInputsSet = false;

	// car.gd's limiter: the throttle fades over the last 1.5 m/s (car.gd: 2.5, but Chaos drags more), and over the cap the brakes go on.
	const float V = GetForwardSpeed();
	const float Cap = SpeedCap > 0.f ? FMath::Min(SpeedCap, TopSpeed) : TopSpeed;
	float Throttle = InThrottle > 0.f ? InThrottle * Power * FMath::Clamp((Cap - V) / 150.f, 0.f, 1.f) : 0.f;
	float Brake = InThrottle < 0.f ? -InThrottle : 0.f;
	if (V > Cap + 100.f)
	{
		Throttle = 0.f;
		Brake = 1.f;
	}
	UChaosVehicleMovementComponent* M = GetVehicleMovement();
	M->SetThrottleInput(Throttle);
	M->SetBrakeInput(Brake);                    // brake when moving, reverse when stopped (bReverseAsBrake)
	M->SetSteeringInput(InSteer);
	M->SetHandbrakeInput(bInHandbrake);
}

UStrangeCarFrontWheel::UStrangeCarFrontWheel()
{
	AxleType = EAxleType::Front;
	WheelRadius = Tune::WheelRadius;
	WheelWidth = Tune::WheelWidth;
	bAffectedBySteering = true;
	MaxSteerAngle = Tune::SteerLock;
	bAffectedByEngine = false;
	bAffectedByHandbrake = false;
	MaxBrakeTorque = Tune::BrakeTorqueFront;
	FrictionForceMultiplier = 2.f * Tune::Grip;      // Chaos's default is 2
	SuspensionMaxRaise = 11.f;                  // car.gd bump_travel / droop_travel
	SuspensionMaxDrop = 13.f;
	SuspensionDampingRatio = 0.38f;
	SpringRate = Tune::SpringRateFront;
	SpringPreload = 0.f;
	RollbarScaling = 0.25f;                     // anti_roll
}

UStrangeCarRearWheel::UStrangeCarRearWheel()
{
	AxleType = EAxleType::Rear;
	WheelRadius = Tune::WheelRadius;
	WheelWidth = Tune::WheelWidth;
	bAffectedBySteering = false;
	MaxSteerAngle = 0.f;
	bAffectedByEngine = true;
	bAffectedByHandbrake = true;
	bTractionControlEnabled = true;             // car.gd trims the engine before the rear steps out
	MaxBrakeTorque = Tune::BrakeTorqueRear;
	MaxHandBrakeTorque = 3000.f;
	FrictionForceMultiplier = 2.f * Tune::Grip;
	SuspensionMaxRaise = 11.f;
	SuspensionMaxDrop = 13.f;
	SuspensionDampingRatio = 0.38f;
	SpringRate = Tune::SpringRateRear;
	SpringPreload = 0.f;
	RollbarScaling = 0.25f;
}

namespace
{
	struct FStrangeCarAnimProxy : public FVehicleAnimationInstanceProxy
	{
		using FVehicleAnimationInstanceProxy::FVehicleAnimationInstanceProxy;

		virtual bool Evaluate(FPoseContext& Output) override
		{
			Output.ResetToRefPose();
			const FBoneContainer& Bones = Output.Pose.GetBoneContainer();
			for (const FWheelAnimationData& W : GetWheelAnimData())
			{
				const int32 MeshIndex = Bones.GetPoseBoneIndexForBoneName(W.BoneName);
				const FCompactPoseBoneIndex I = MeshIndex == INDEX_NONE ? FCompactPoseBoneIndex(INDEX_NONE)
					: Bones.MakeCompactPoseIndex(FMeshPoseBoneIndex(MeshIndex));
				if (I.IsValid())
				{
					// ponytail: local space = component space, true while the wheel bones hang off an unrotated root.
					FTransform& T = Output.Pose[I];
					T.SetRotation(FQuat(W.RotOffset) * T.GetRotation());
					T.AddToTranslation(W.LocOffset);
				}
			}
			return true;
		}
	};
}

FAnimInstanceProxy* UStrangeCarAnim::CreateAnimInstanceProxy()
{
	return new FStrangeCarAnimProxy(this);
}

void UStrangeCarAnim::DestroyAnimInstanceProxy(FAnimInstanceProxy* InProxy)
{
	delete InProxy;     // the parent's proxy is a member it never deletes; ours is new'd
}

void UStrangeCarAnim::NativeInitializeAnimation()
{
	const AActor* Owner = GetOwningActor();
	if (const UChaosWheeledVehicleMovementComponent* V = Owner ? Owner->FindComponentByClass<UChaosWheeledVehicleMovementComponent>() : nullptr)
	{
		SetWheeledVehicleComponent(V);
		GetProxyOnGameThread<FStrangeCarAnimProxy>().SetWheeledVehicleComponent(V);
	}
}
