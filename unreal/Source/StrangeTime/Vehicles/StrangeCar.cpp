#include "StrangeCar.h"
#include "TyreFx.h"

#include "Camera/CameraComponent.h"
#include "ChaosWheeledVehicleMovementComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Containers/Ticker.h"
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
#include "HAL/IConsoleManager.h"

static TAutoConsoleVariable<int32> CVarCarPrewarm(TEXT("st.CarPrewarm"), 1,
	TEXT("1: compile the live cars' shaders at the level's start. 0: at the nick (the car isn't drawn until they're done)."));

// The numbers below are car.gd's, turned into Chaos's terms (tools/cars/cargd_ref.py prints what
// car.gd does in a straight line; the PR that tuned this has the two side by side). They were tuned
// on the hatchback; every other body is the same model scaled by its mass, wheel size and wheelbase
// (Scale below), so nothing is tuned by hand per body.
namespace Tune
{
	constexpr float Mass = 1100.f;             // kg (the hatchback)
	constexpr float WheelRadius = 27.1f;       // cm: the hatchback's wheel bones sit 27 cm off the ground
	constexpr float WheelWidth = 22.f;
	constexpr float SteerLock = 34.f;          // degrees at walking pace (car.gd lock_slow 0.6 rad)
	constexpr float SteerLockFast = 0.142f;    // share of the lock left at 85 mph (car.gd: lock_fast 0.085 rad)
	constexpr float SpringPerKgFront = 0.1838f; // per kg on the axle: the hatch's 109 and 95 (measured to sit it at the model's rest
	constexpr float SpringPerKgRear = 0.1873f;  // height), over its 54/46 front/rear weight
	constexpr float Grip = 1.15f;              // car.gd grip
	constexpr float BrakeTorqueFront = 870.f;  // Nm: 1 g, 62% on the front (brake_g, brake_front)
	constexpr float BrakeTorqueRear = 540.f;
	constexpr float ComAhead = 0.039f;         // the hatch's COM, ahead of the wheelbase midpoint, in wheelbases
	constexpr float ComHeight = 1.4f;          // and its height, in hub heights (car.gd: at hub height; Chaos's mesh COM spun it)
	constexpr float ChassisArea = 180.f * 150.f; // the hatch's, for the drag
}

namespace
{
	/** A body: its skeletal mesh, the paint slot, its mass, where its wheel bones sit (cm) and the mesh's half-size. */
	struct FBody
	{
		const TCHAR* Mesh;
		const TCHAR* PaintSlot;
		float Mass;
		float XFront, XRear, HubFront, HubRear;
		float ExtX, ExtY, ExtZ;
	};

	const FBody& BodyOf(EStrangeBody B)
	{
		static const FBody Bodies[] = {
			{TEXT("/Game/VehicleVarietyPack/Skeletons/SK_Hatchback.SK_Hatchback"), TEXT("M_Hatchback_BODY"), 1100.f, 118.f, -120.f, 27.1f, 27.1f, 197.f, 90.f, 61.8f},
			{TEXT("/Game/VehicleVarietyPack/Skeletons/SK_SportsCar.SK_SportsCar"), TEXT("M_Exterior"), 1300.f, 119.3f, -135.1f, 30.2f, 34.1f, 218.f, 112.f, 56.6f},
			{TEXT("/Game/VehicleVarietyPack/Skeletons/SK_SUV.SK_SUV"), TEXT("M_Body"), 1800.f, 150.4f, -114.1f, 37.6f, 37.8f, 210.6f, 98.2f, 83.4f},
			{TEXT("/Game/VehicleVarietyPack/Skeletons/SK_Pickup.SK_Pickup"), TEXT("Pickup_Body"), 2000.f, 144.7f, -110.7f, 30.3f, 30.3f, 214.5f, 95.6f, 71.3f},
		};
		return Bodies[static_cast<int32>(B)];
	}

	float FrontShare(const FBody&) { return 0.5f + Tune::ComAhead; }    // the share of the weight on the front axle
}

AStrangeCar::AStrangeCar(const FObjectInitializer& Init) : AStrangeCar(Init, EStrangeBody::Hatch)
{
}

AStrangeCar::AStrangeCar(const FObjectInitializer& Init, EStrangeBody InBody) : Super(Init), Body(InBody)
{
	PrimaryActorTick.bCanEverTick = true;

	const FBody& B = BodyOf(Body);
	const float Scale = B.Mass / Tune::Mass;
	ConstructorHelpers::FObjectFinder<USkeletalMesh> BodyMesh(B.Mesh);
	USkeletalMeshComponent* M = GetMesh();
	if (BodyMesh.Succeeded())
	{
		M->SetSkeletalMesh(BodyMesh.Object);
	}
	ExitSide = B.ExtY + 50.f;
	M->SetAnimInstanceClass(UStrangeCarAnim::StaticClass());
	M->BodyInstance.bSimulatePhysics = true;

	UChaosWheeledVehicleMovementComponent* V = CastChecked<UChaosWheeledVehicleMovementComponent>(GetVehicleMovement());
	V->Mass = B.Mass;
	V->ChassisWidth = 2.f * B.ExtY;
	V->ChassisHeight = 2.43f * B.ExtZ;
	// 0.5 rho Cd A = car.gd's drag, 0.42 N per (m/s)^2 for the hatch; kept in proportion to the mass, so every body
	// accelerates and tops out alike (car.gd has one car model).
	const float AreaRatio = Tune::ChassisArea / (V->ChassisWidth * V->ChassisHeight);
	V->DragCoefficient = 0.25f * Scale * AreaRatio;
	V->DownforceCoefficient = 0.5f * Scale * AreaRatio;
	// The mesh's own COM came out 17 cm behind the midpoint and 69 cm up (car.gd: hub height, 35 cm): it spun at
	// full lock. A hatch is about 55/45 front-heavy and carries its weight low.
	V->SetRequiresControllerForInputs(false);   // traffic and the bench drive it with nobody in it
	V->bEnableCenterOfMassOverride = true;
	V->CenterOfMassOverride = FVector((B.XFront + B.XRear) * 0.5f + Tune::ComAhead * (B.XFront - B.XRear), 0.f, Tune::ComHeight * (B.HubFront + B.HubRear) * 0.5f);

	V->WheelSetups.SetNum(4);
	const TCHAR* Bones[] = {TEXT("Wheel_Front_Left"), TEXT("Wheel_Front_Right"), TEXT("Wheel_Rear_Left"), TEXT("Wheel_Rear_Right")};
	TSubclassOf<UChaosVehicleWheel> Front = UStrangeCarFrontWheel::StaticClass(), Rear = UStrangeCarRearWheel::StaticClass();
	switch (Body)
	{
	case EStrangeBody::Sports: Front = UStrangeSportsFrontWheel::StaticClass(); Rear = UStrangeSportsRearWheel::StaticClass(); break;
	case EStrangeBody::Suv: Front = UStrangeSuvFrontWheel::StaticClass(); Rear = UStrangeSuvRearWheel::StaticClass(); break;
	case EStrangeBody::Pickup: Front = UStrangePickupFrontWheel::StaticClass(); Rear = UStrangePickupRearWheel::StaticClass(); break;
	default: break;
	}
	for (int32 I = 0; I < 4; ++I)
	{
		V->WheelSetups[I].BoneName = Bones[I];
		V->WheelSetups[I].WheelClass = I < 2 ? Front : Rear;
	}

	// Engine: car.gd launches at 5.2 m/s^2 (grip-limited) and is power-limited past 12 m/s, which is
	// 69 kW. Chaos loses more to its drivetrain, so 212 Nm flat to 3300 rpm (measured: car.gd's 0-60), constant power after.
	// Torque goes with the mass, and the final drive with the driven wheel's radius: the same force per kg at the
	// same road speed, so every body does car.gd's 0-60 and top speed.
	const float DrivenRadius = B.HubRear / Tune::WheelRadius;
	V->EngineSetup.MaxTorque = 212.f * Scale;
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
	V->TransmissionSetup.FinalRatio = 3.0f * DrivenRadius;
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
	Boom->SetRelativeLocation(FVector(0.f, 0.f, 1.94f * B.ExtZ));
	Boom->SetRelativeRotation(FRotator(-12.f, 0.f, 0.f));
	Boom->TargetArmLength = 650.f * B.ExtX / 197.f;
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
	return FTransform(GetActorRotation(), GetActorTransform().TransformPosition(FVector(20.f, ExitSide, 20.f)));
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
	/** The parked car's mesh: the body it becomes (the same car, so a nick keeps its body). All four face +X, as the hatch always did (build_area.py places them at yaw - face). */
	bool KindOf(const UStaticMesh* M, EStrangeBody& Body, float& Face)
	{
		static const TPair<const TCHAR*, EStrangeBody> Meshes[] = {
			{TEXT("SM_Hatchback"), EStrangeBody::Hatch}, {TEXT("SM_SportsCar"), EStrangeBody::Sports},
			{TEXT("SM_SUV"), EStrangeBody::Suv}, {TEXT("SM_Pickup"), EStrangeBody::Pickup}};
		const FString N = M ? M->GetName() : FString();
		Face = 0.f;
		for (const TPair<const TCHAR*, EStrangeBody>& P : Meshes)
		{
			if (N == P.Key)
			{
				Body = P.Value;
				return true;
			}
		}
		return false;
	}

	struct FParkedCar
	{
		UInstancedStaticMeshComponent* Comp = nullptr;
		int32 Index = INDEX_NONE;
		FTransform At;
		float Face = 0.f;
		EStrangeBody Body = EStrangeBody::Hatch;
		float Dist = TNumericLimits<float>::Max();
	};

	FParkedCar NearestParked(UWorld* World, const FVector& At, float Radius)
	{
		FParkedCar Best;
		// ponytail: a scan of every instance, ~1000 of them: fine on a keypress, index it if it ever runs per frame.
		for (TObjectIterator<UInstancedStaticMeshComponent> It; It; ++It)
		{
			EStrangeBody Body;
			float Face;
			if (It->GetWorld() != World || !KindOf(It->GetStaticMesh(), Body, Face))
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
						Best.Body = Body;
						Best.Dist = D;
					}
				}
			}
		}
		return Best;
	}

	/** The paint is whichever of the parked car's materials is a car paint (M_carpaint_0..7). */
	UMaterialInterface* PaintOf(const UInstancedStaticMeshComponent* Parked)
	{
		for (int32 M = 0; M < Parked->GetNumMaterials(); ++M)
		{
			UMaterialInterface* Mat = Parked->GetMaterial(M);
			if (Mat && Mat->GetName().Contains(TEXT("carpaint")))
			{
				return Mat;
			}
		}
		return nullptr;
	}

	UClass* ClassOf(EStrangeBody Body)
	{
		switch (Body)
		{
		case EStrangeBody::Sports: return AStrangeCarSports::StaticClass();
		case EStrangeBody::Suv: return AStrangeCarSuv::StaticClass();
		case EStrangeBody::Pickup: return AStrangeCarPickup::StaticClass();
		default: return AStrangeCar::StaticClass();
		}
	}
}

void AStrangeCar::PrecacheParked(UObject* Owner, TArray<TObjectPtr<UObject>>& Held)
{
	if (!CVarCarPrewarm.GetValueOnGameThread())
	{
		return;
	}
	// Each body in each paint parked here, as a component never put in the world: setting it up is enough to
	// start its pipeline states compiling. The engine draws nothing until they're done, so a nick without this
	// leaves the car invisible for that long.
	TSet<TPair<EStrangeBody, UMaterialInterface*>> Seen;
	for (TObjectIterator<UInstancedStaticMeshComponent> It; It; ++It)
	{
		EStrangeBody Body;
		float Face;
		if (It->GetWorld() != Owner->GetWorld() || !It->GetInstanceCount() || !KindOf(It->GetStaticMesh(), Body, Face))
		{
			continue;
		}
		UMaterialInterface* Paint = PaintOf(*It);
		bool bDone = false;
		Seen.Add({Body, Paint}, &bDone);
		if (bDone)
		{
			continue;
		}
		USkeletalMeshComponent* Live = CastChecked<AStrangeCar>(ClassOf(Body)->GetDefaultObject())->GetMesh();
		USkeletalMeshComponent* M = NewObject<USkeletalMeshComponent>(Owner, NAME_None, RF_Transient, Live);
		if (Paint)
		{
			M->SetMaterialByName(BodyOf(Body).PaintSlot, Paint);
		}
		M->PrecachePSOs();
		Held.Add(M);
	}
	UE_LOG(LogStrangeTime, Display, TEXT("Cars: shaders asked for at the level's start, %d body and paint pairs"), Held.Num());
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
	UMaterialInterface* Paint = PaintOf(P.Comp);
	const FRotator Heading(0.f, P.At.Rotator().Yaw + P.Face, 0.f);
	const FVector Where = P.At.GetLocation() + FVector(0.f, 0.f, 15.f);    // it settles onto its springs
	P.Comp->RemoveInstance(P.Index);                                      // first, so it doesn't spawn inside its own ghost
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	AStrangeCar* Car = Cast<AStrangeCar>(World->SpawnActor(ClassOf(P.Body), &Where, &Heading, Params));
	UE_LOG(LogStrangeTime, Display, TEXT("Nick: %s instance %d of %s, paint %s"), *GetNameSafe(Car), P.Index, *GetNameSafe(P.Comp->GetStaticMesh()), *GetNameSafe(Paint));
	if (Car && Paint)
	{
		Car->GetMesh()->SetMaterialByName(BodyOf(P.Body).PaintSlot, Paint);
	}
	if (Car)
	{
		// How long the new car goes undrawn (the parked one is already gone): counted at the end of each frame.
		FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateLambda(
			[Weak = TWeakObjectPtr<AStrangeCar>(Car), Frames = 0, From = FPlatformTime::Seconds()](float) mutable
			{
				const AStrangeCar* C = Weak.Get();
				if (C && !C->GetMesh()->GetSceneProxy() && Frames < 600)
				{
					++Frames;
					return true;
				}
				UE_LOG(LogStrangeTime, Display, TEXT("Nick: car undrawn for %d frames (%.0f ms)"), Frames, (FPlatformTime::Seconds() - From) * 1000.0);
				return false;
			}));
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

void UStrangeCarWheel::Setup(EStrangeBody Body, bool bFront)
{
	const FBody& B = BodyOf(Body);
	const float R = bFront ? B.HubFront : B.HubRear;
	const float Scale = B.Mass / Tune::Mass;
	const float Brake = Scale * R / Tune::WheelRadius;       // a stop in the same g needs torque with the mass and the wheel's radius
	const float Share = bFront ? FrontShare(B) : 1.f - FrontShare(B);
	WheelRadius = R;
	WheelWidth = Tune::WheelWidth * R / Tune::WheelRadius;
	FrictionForceMultiplier = 2.f * Tune::Grip;      // Chaos's default is 2
	SuspensionMaxRaise = 11.f;                  // car.gd bump_travel / droop_travel
	SuspensionMaxDrop = 13.f;
	SuspensionDampingRatio = 0.38f;
	SpringRate = (bFront ? Tune::SpringPerKgFront : Tune::SpringPerKgRear) * B.Mass * Share;
	SpringPreload = 0.f;
	RollbarScaling = 0.25f;                     // anti_roll
	if (bFront)
	{
		AxleType = EAxleType::Front;
		bAffectedBySteering = true;
		MaxSteerAngle = Tune::SteerLock;
		bAffectedByEngine = false;
		bAffectedByHandbrake = false;
		MaxBrakeTorque = Tune::BrakeTorqueFront * Brake;
	}
	else
	{
		AxleType = EAxleType::Rear;
		bAffectedBySteering = false;
		MaxSteerAngle = 0.f;
		bAffectedByEngine = true;
		bAffectedByHandbrake = true;
		bTractionControlEnabled = true;             // car.gd trims the engine before the rear steps out
		MaxBrakeTorque = Tune::BrakeTorqueRear * Brake;
		MaxHandBrakeTorque = 3000.f * Brake;
	}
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
