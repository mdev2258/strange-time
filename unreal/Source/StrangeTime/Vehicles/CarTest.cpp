#include "CarTest.h"

#include "StrangeCar.h"
#include "../StrangeTime.h"
#include "Engine/StaticMesh.h"
#include "Engine/StaticMeshActor.h"
#include "Engine/World.h"
#include "Components/StaticMeshComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "PhysicsEngine/BodySetup.h"
#include "ChaosWheeledVehicleMovementComponent.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "UnrealClient.h"
#include "Camera/CameraActor.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Materials/MaterialInterface.h"
#include "GameFramework/PlayerController.h"

namespace
{
	constexpr float Mph = 44.704f;                  // cm/s
	const FVector Runway(0.f, 0.f, 500000.f);       // where the test's runway starts: 5 km up, clear of any map
}

bool UCarTestSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	const UWorld* World = Cast<UWorld>(Outer);
	return World && World->IsGameWorld() && (FParse::Param(FCommandLine::Get(), TEXT("CarTest"))
		|| FCString::Strifind(FCommandLine::Get(), TEXT("CarDrive=")) || FCString::Strifind(FCommandLine::Get(), TEXT("CarNick")) || FCString::Strifind(FCommandLine::Get(), TEXT("CarRunway")));
}

bool UCarTestSubsystem::SpawnCar(UWorld* World)
{
	APlayerController* PC = UGameplayStatics::GetPlayerController(World, 0);
	if (!PC)
	{
		return false;    // not yet: try next frame
	}
	FString NickArg;
	if (FParse::Value(FCommandLine::Get(), TEXT("CarNick="), NickArg, false))
	{
		TArray<FString> Xy;
		NickArg.ParseIntoArray(Xy, TEXT(","));
		AStrangeCar* Nicked = Xy.Num() >= 2 ? AStrangeCar::NickNearest(World, FVector(FCString::Atod(*Xy[0]), FCString::Atod(*Xy[1]), 0.0), 300.f) : nullptr;
		UE_LOG(LogStrangeTime, Display, TEXT("CarTest: nicked %s"), Nicked ? *Nicked->GetActorTransform().ToHumanReadableString() : TEXT("nothing"));
		if (Nicked)
		{
			NickRoute = {Nicked->GetActorLocation(), Nicked->GetActorLocation() + Nicked->GetActorForwardVector() * 8000.f};
			Car = Nicked;
			Next(EPhase::Nick);
		}
		else
		{
			Next(EPhase::Done);
		}
		return true;
	}
	bTest = FParse::Param(FCommandLine::Get(), TEXT("CarTest"));
	TArray<FVector> Route;
	float Speed = 1340.f;
	FVector At = Runway + FVector(500.f, 0.f, 120.f);
	FRotator Facing = FRotator::ZeroRotator;
	const bool bRunway = FParse::Param(FCommandLine::Get(), TEXT("CarRunway"));     // the flat strip, with a car on a route along it (for the tyre effects)
	if (bTest || bRunway)
	{
		// 8 km of flat, 400 m wide (room for the skidpad at the end): enough to find the top speed and stop again.
		AStaticMeshActor* Strip = World->SpawnActor<AStaticMeshActor>(Runway + FVector(400000.f, 0.f, -50.f), FRotator::ZeroRotator);
		Strip->GetStaticMeshComponent()->SetMobility(EComponentMobility::Movable);   // a static one won't take a mesh after BeginPlay
		Strip->GetStaticMeshComponent()->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube")));
		Strip->SetActorScale3D(FVector(8000.f, 400.f, 1.f));
		FParse::Value(FCommandLine::Get(), TEXT("CarSpeed="), Speed);
		Route = {At, At + FVector(300000.f, 0.f, 0.f)};
	}
	else
	{
		FString Arg;
		FParse::Value(FCommandLine::Get(), TEXT("CarDrive="), Arg, false);
		FParse::Value(FCommandLine::Get(), TEXT("CarSpeed="), Speed);
		TArray<FString> Points;
		Arg.ParseIntoArray(Points, TEXT(";"));
		for (const FString& P : Points)
		{
			TArray<FString> Xyz;
			if (P.ParseIntoArray(Xyz, TEXT(",")) == 3)
			{
				Route.Add(FVector(FCString::Atod(*Xyz[0]), FCString::Atod(*Xyz[1]), FCString::Atod(*Xyz[2])));
			}
		}
		if (Route.Num() < 2)
		{
			UE_LOG(LogStrangeTime, Error, TEXT("CarTest: -CarDrive wants X,Y,Z;X,Y,Z;..., got '%s'"), *Arg);
			Next(EPhase::Done);
			return true;
		}
		At = Route[0] + FVector(0.f, 0.f, 80.f);
		FHitResult Ground;
		if (World->LineTraceSingleByChannel(Ground, Route[0] + FVector(0.f, 0.f, 400.f), Route[0] - FVector(0.f, 0.f, 1000.f), ECC_Visibility))
		{
			At.Z = Ground.Location.Z + 80.f;    // the route's Z is only a guess at the road
		}
		Facing = (Route[1] - Route[0]).GetSafeNormal2D().Rotation();
	}
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AdjustIfPossibleButAlwaysSpawn;
	UClass* Class = AStrangeCar::StaticClass();
	FString BodyArg;
	FParse::Value(FCommandLine::Get(), TEXT("CarBody="), BodyArg);       // hatch (default), sports, suv, pickup
	if (BodyArg == TEXT("sports")) { Class = AStrangeCarSports::StaticClass(); }
	else if (BodyArg == TEXT("suv")) { Class = AStrangeCarSuv::StaticClass(); }
	else if (BodyArg == TEXT("pickup")) { Class = AStrangeCarPickup::StaticClass(); }
	AStrangeCar* C = Cast<AStrangeCar>(World->SpawnActor(Class, &At, &Facing, Params));
	if (!C)
	{
		UE_LOG(LogStrangeTime, Error, TEXT("CarTest: couldn't spawn the car"));
		Next(EPhase::Done);
		return true;
	}
	if (FCString::Strifind(FCommandLine::Get(), TEXT("BenchView=")) == nullptr)
	{
		PC->Possess(C);      // with -BenchView the bench has the camera, so leave it be
	}
	if (FParse::Param(FCommandLine::Get(), TEXT("CarNoAnim")))
	{
		C->GetMesh()->SetAnimInstanceClass(nullptr);    // the reference pose, to check the wheel animation against
	}
	if (!bTest)
	{
		C->DriveRoute(Route, Speed);
	}
	Car = C;
	UE_LOG(LogStrangeTime, Display, TEXT("CarTest: %s at %s"), bTest ? TEXT("straight-line test") : TEXT("driving the route"), *At.ToCompactString());
	return true;
}

void UCarTestSubsystem::NickRow(UWorld* World)
{
	// A row of parked cars, one of each body, so the nick can be checked per type whatever the level has parked.
	APlayerController* PC = UGameplayStatics::GetPlayerController(World, 0);
	FString Arg, Out;
	FParse::Value(FCommandLine::Get(), TEXT("CarNickRow="), Arg, false);
	FParse::Value(FCommandLine::Get(), TEXT("BenchOut="), Out);
	TArray<FString> Points;
	Arg.ParseIntoArray(Points, TEXT(";"));
	TArray<FVector> Route;
	for (const FString& P : Points)
	{
		TArray<FString> Xyz;
		if (P.ParseIntoArray(Xyz, TEXT(",")) == 3)
		{
			Route.Add(FVector(FCString::Atod(*Xyz[0]), FCString::Atod(*Xyz[1]), FCString::Atod(*Xyz[2])));
		}
	}
	if (!PC || Route.Num() < 2)
	{
		return;
	}
	const FVector Dir = (Route[1] - Route[0]).GetSafeNormal2D();
	static ACameraActor* Cam = nullptr;
	if (RowStage == 0)
	{
		static const TCHAR* Meshes[] = {TEXT("SM_Hatchback"), TEXT("SM_SUV"), TEXT("SM_SportsCar"), TEXT("SM_Pickup")};
		static const TCHAR* Slots[] = {TEXT("M_Hatchback_BODY"), TEXT("M_Main"), TEXT("Mi_SportsCar_Body"), TEXT("Pickup_Body")};
		AActor* Holder = World->SpawnActor<AActor>(Route[0], FRotator::ZeroRotator);
		USceneComponent* Root = NewObject<USceneComponent>(Holder);
		Holder->SetRootComponent(Root);
		Root->RegisterComponent();
		for (int32 I = 0; I < 4; ++I)
		{
			UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Game/VehicleVarietyPack/Meshes/%s.%s"), Meshes[I], Meshes[I]));
			UMaterialInterface* Paint = LoadObject<UMaterialInterface>(nullptr, *FString::Printf(TEXT("/Game/Area/Materials/M_carpaint_%d.M_carpaint_%d"), I * 2, I * 2));
			if (!M)
			{
				UE_LOG(LogStrangeTime, Error, TEXT("CarTest: no %s"), Meshes[I]);
				continue;
			}
			UInstancedStaticMeshComponent* Comp = NewObject<UInstancedStaticMeshComponent>(Holder);
			Comp->SetStaticMesh(M);
			Comp->SetMobility(EComponentMobility::Movable);
			if (Paint)
			{
				Comp->SetMaterial(M->GetMaterialIndex(Slots[I]), Paint);
			}
			Comp->RegisterComponent();
			FVector P = Route[0] + Dir * (600.f * I) + FVector(0.f, 0.f, 0.f);
			FHitResult Ground;
			if (World->LineTraceSingleByChannel(Ground, P + FVector(0.f, 0.f, 3000.f), P - FVector(0.f, 0.f, 3000.f), ECC_Visibility))
			{
				P.Z = Ground.Location.Z;
			}
			Comp->AddInstance(FTransform(Dir.Rotation(), P), true);
			UE_LOG(LogStrangeTime, Display, TEXT("CarTest: parked %s at %s paint %s"), Meshes[I], *P.ToCompactString(), *GetNameSafe(Paint));
		}
		RowCentre = Route[0] + Dir * 900.f;
		const FVector Side(-Dir.Y, Dir.X, 0.f);      // from behind the row, a bit to one side and up, so all four show
		Cam = World->SpawnActor<ACameraActor>(Route[0] - Dir * 900.f + Side * 350.f + FVector(0.f, 0.f, 330.f), FRotator::ZeroRotator);
		Cam->SetActorRotation((RowCentre + FVector(0.f, 0.f, 60.f) - Cam->GetActorLocation()).Rotation());
		PC->SetViewTarget(Cam);
		RowStage = 1;
		return;
	}
	if (RowStage == 1 && T > 4.0)
	{
		FScreenshotRequest::RequestScreenshot(Out / TEXT("nick-before.png"), false, false);
		RowStage = 2;
	}
	else if (RowStage == 2 && T > 5.0)
	{
		for (int32 I = 0; I < 4; ++I)
		{
			AStrangeCar* N = AStrangeCar::NickNearest(World, Route[0] + Dir * (600.f * I), 250.f);
			UE_LOG(LogStrangeTime, Display, TEXT("CarTest: nick %d -> %s"), I, N ? *N->GetClass()->GetName() : TEXT("nothing"));
		}
		RowStage = 3;
	}
	else if (RowStage == 3 && T > 8.0)
	{
		FScreenshotRequest::RequestScreenshot(Out / TEXT("nick-after.png"), false, false);
		RowStage = 4;
	}
}

void UCarTestSubsystem::Tick(float DeltaTime)
{
	T += DeltaTime;
	PhaseT += DeltaTime;
	if (FCString::Strifind(FCommandLine::Get(), TEXT("CarNickRow=")))
	{
		NickRow(GetWorld());
		return;
	}
	if (Phase == EPhase::Spawn)
	{
		if (SpawnCar(GetWorld()) && Phase == EPhase::Spawn)
		{
			Next(bTest ? EPhase::Launch : EPhase::Done);
		}
		return;
	}
	AStrangeCar* C = Car.Get();
	if (C && !bTest && Phase == EPhase::Done)
	{
		// -CarSkid: a handbrake turn at 5 s on the route, for the tyre effects. -CarChase: a camera behind the car.
		if (FMath::FloorToInt(T) != FMath::FloorToInt(T - DeltaTime))
		{
			UE_LOG(LogStrangeTime, Display, TEXT("CarTest: t=%.0f at %s speed %.0f yaw %.0f"), T, *C->GetActorLocation().ToCompactString(), C->GetForwardSpeed(), C->GetActorRotation().Yaw);
		}
		if (FParse::Param(FCommandLine::Get(), TEXT("CarSkid")))
		{
			float At0 = 5.f;
			FParse::Value(FCommandLine::Get(), TEXT("CarSkidAt="), At0);    // seconds in; the default suits the long strip
			if (T > At0 && T < At0 + 1.0)
			{
				C->SetInputs(0.4f, 0.8f, true);
			}
			// The bench's own shot comes at the end of its run; these are mid-skid.
			FString Out;
			FParse::Value(FCommandLine::Get(), TEXT("BenchOut="), Out);
			const float ShotAt[] = {At0 + 0.5f, At0 + 1.0f, At0 + 1.6f};
			static const TCHAR* ShotName[] = {TEXT("skid-1.png"), TEXT("skid-2.png"), TEXT("skid-3.png")};
			for (int32 I = 0; I < 3; ++I)
			{
				if (T > ShotAt[I] && SkidShots == I && !Out.IsEmpty())
				{
					FScreenshotRequest::RequestScreenshot(Out / ShotName[I], false, false);
					++SkidShots;
				}
			}
		}
		if (FParse::Param(FCommandLine::Get(), TEXT("CarChase")))
		{
			APlayerController* PC = UGameplayStatics::GetPlayerController(GetWorld(), 0);
			if (!ChaseCam && PC)
			{
				ChaseCam = GetWorld()->SpawnActor<ACameraActor>(C->GetActorLocation(), C->GetActorRotation());
				PC->SetViewTarget(ChaseCam);
				ChaseYaw = C->GetActorRotation().Yaw;
			}
			if (ChaseCam)
			{
				const FVector Heading = C->GetVelocity().GetSafeNormal2D();
				if (C->GetVelocity().Size2D() > 300.f)
				{
					ChaseYaw = ChaseYaw + FMath::FindDeltaAngleDegrees(ChaseYaw, Heading.Rotation().Yaw) * FMath::Min(1.f, DeltaTime * 2.5f);    // follows the way it's going, not the way it's pointing
				}
				const FVector Back = FRotator(0.f, ChaseYaw, 0.f).Vector();
				const FVector Eye = C->GetActorLocation() - Back * 520.f + FVector(0.f, 0.f, 190.f);
				ChaseCam->SetActorLocationAndRotation(Eye, (C->GetActorLocation() + FVector(0.f, 0.f, 70.f) - Eye).Rotation());
			}
		}
	}
	if (!C || Phase == EPhase::Done)
	{
		return;
	}
	if (Phase == EPhase::Nick)
	{
		if (FMath::FloorToInt(PhaseT) != FMath::FloorToInt(PhaseT - DeltaTime))
		{
			UE_LOG(LogStrangeTime, Display, TEXT("CarTest: nick t=%.0f at %s speed %.0f"), PhaseT, *C->GetActorLocation().ToCompactString(), C->GetForwardSpeed());
		}
		if (PhaseT > 5.0 && !bNickDriving)
		{
			bNickDriving = true;
			for (float Z : {30.f, 70.f})
			{
				FHitResult Hit;
				const FVector From = C->GetActorLocation() + FVector(0.f, 0.f, Z) + C->GetActorForwardVector() * 150.f;
				if (C->GetWorld()->LineTraceSingleByChannel(Hit, From, From + C->GetActorForwardVector() * 1500.f, ECC_Visibility, FCollisionQueryParams(NAME_None, false, C)))
				{
					UE_LOG(LogStrangeTime, Display, TEXT("CarTest: nick, at z %.0f the road ahead is blocked %.0f cm on by %s (%s)"), Z, Hit.Distance + 150.f, *GetNameSafe(Hit.GetActor()), *GetNameSafe(Hit.GetComponent()));
				}
			}
			C->DriveRoute(NickRoute, 500.f);
		}
		return;
	}
	const float V = C->GetForwardSpeed();
	if (!bDumped && T > 3.0 && bTest)
	{
		bDumped = true;
		UChaosWheeledVehicleMovementComponent* VM = CastChecked<UChaosWheeledVehicleMovementComponent>(C->GetVehicleMovement());
		USkeletalMeshComponent* Mesh = C->GetMesh();
		for (int32 I = 0; I < VM->WheelSetups.Num(); ++I)
		{
			const UChaosVehicleWheel* W = VM->Wheels.IsValidIndex(I) ? VM->Wheels[I].Get() : nullptr;
			UE_LOG(LogStrangeTime, Display, TEXT("CarDump: wheel %d bone %s class %s steer %d maxSteer %.1f engine %d handbrake %d offset %s boneLocal %s cornering %.0f slipThr %.2f skidThr %.2f sideSlip %.2f"),
				I, *VM->WheelSetups[I].BoneName.ToString(), *GetNameSafe(VM->WheelSetups[I].WheelClass),
				W ? W->bAffectedBySteering : -1, W ? W->MaxSteerAngle : -1.f, W ? W->bAffectedByEngine : -1, W ? W->bAffectedByHandbrake : -1,
				W ? *W->Offset.ToCompactString() : TEXT("?"), *Mesh->GetBoneLocation(VM->WheelSetups[I].BoneName, EBoneSpaces::ComponentSpace).ToCompactString(),
				W ? W->CorneringStiffness : -1.f, W ? W->SlipThreshold : -1.f, W ? W->SkidThreshold : -1.f, W ? W->SideSlipModifier : -1.f);
		}
		const FVector Com = Mesh->GetCenterOfMass();
		const FVector Inertia = Mesh->GetBodyInstance()->GetBodyInertiaTensor();
		UE_LOG(LogStrangeTime, Display, TEXT("CarDump: COM world-minus-actor (local) %s, inertia tensor %s, mass %.0f, actor %s"),
			*C->GetActorTransform().InverseTransformPosition(Com).ToCompactString(), *Inertia.ToCompactString(), Mesh->GetMass(), *C->GetActorLocation().ToCompactString());
	}
	if (FMath::FloorToInt((T - DeltaTime) / (Phase == EPhase::Corner ? 1.0 : 5.0)) != FMath::FloorToInt(T / (Phase == EPhase::Corner ? 1.0 : 5.0)))
	{
		USkeletalMeshComponent* Mesh = C->GetMesh();
		FString Bodies;
		for (const FBodyInstance* B : Mesh->Bodies)
		{
			Bodies += FString::Printf(TEXT(" %s(%s)"), *B->BodySetup->BoneName.ToString(), Mesh->IsSimulatingPhysics(B->BodySetup->BoneName) ? TEXT("sim") : TEXT("kin"));
		}
		UE_LOG(LogStrangeTime, Display, TEXT("CarTest: phase %d, t %.0f s, %.1f mph, at %s; FL wheel bone %s; bodies%s"), int32(Phase), T, V / Mph,
			*C->GetActorLocation().ToCompactString(), *Mesh->GetBoneLocation(TEXT("Wheel_Front_Left"), EBoneSpaces::ComponentSpace).ToCompactString(), *Bodies);
		UE_LOG(LogStrangeTime, Display, TEXT("CarTest: attitude %s; ride Z FL %.1f RL %.1f (rest: the hub heights in StrangeCar.cpp)"), *C->GetActorRotation().ToCompactString(), Mesh->GetBoneLocation(TEXT("Wheel_Front_Left"), EBoneSpaces::ComponentSpace).Z, Mesh->GetBoneLocation(TEXT("Wheel_Rear_Left"), EBoneSpaces::ComponentSpace).Z);
	}
	// Keep it on the runway's centre line (Y = 0, heading +X).
	const float Steer = FMath::Clamp(-C->GetActorLocation().Y / 400.f - C->GetActorRotation().Yaw / 15.f, -0.3f, 0.3f);
	const double Settle = 1.0;    // let it land on its wheels first
	switch (Phase)
	{
	case EPhase::Launch:
		if (PhaseT < Settle)
		{
			C->SetInputs(0.f, 0.f, false);
			T = 0.0;
			break;
		}
		C->SetInputs(1.f, Steer, false);
		if (ZeroTo60 == 0.f && V >= 60.f * Mph)
		{
			ZeroTo60 = T;
		}
		if (V > Best + 5.f)
		{
			Best = V;
			BestT = T;
		}
		if (T - BestT > 4.0 || T > 90.0)      // no faster for 4 s: that's flat out
		{
			Top = Best;
			Next(EPhase::Stop);
		}
		break;
	case EPhase::Stop:
		C->SetInputs(-1.f, Steer, false);
		if (V < 50.f)
		{
			C->SpeedCap = 32.f * Mph;     // a touch over, so it gets to 30 and the brakes start there
			Next(EPhase::ToThirty);
		}
		break;
	case EPhase::ToThirty:
		C->SetInputs(1.f, Steer, false);
		if (V >= 30.f * Mph || PhaseT > 20.0)
		{
			Start = C->GetActorLocation();
			UE_LOG(LogStrangeTime, Display, TEXT("CarTest: braking from %.1f mph"), V / Mph);
			Next(EPhase::Brake);
		}
		break;
	case EPhase::Brake:
		C->SetInputs(-1.f, Steer, false);
		if (V < 5.f)
		{
			StopDist = FVector::Dist2D(Start, C->GetActorLocation()) / 100.f;
			C->SpeedCap = 30.f * Mph;     // Neil: 30 mph limiter, 60% of the engine
			C->Power = 0.6f;
			Next(EPhase::Neil);
		}
		break;
	case EPhase::Neil:
		C->SetInputs(1.f, Steer, false);
		if (PhaseT > 15.0)
		{
			NeilSpeed = V;
			C->SpeedCap = 45.f * Mph;     // the skidpad: up to 45, then full lock
			C->Power = 1.f;
			Next(EPhase::Corner);
		}
		break;
	case EPhase::Corner:
		if (PhaseT < 6.0)
		{
			C->SetInputs(1.f, Steer, false);
			break;
		}
		{
			float CornerThrottle = 1.f;     // -CarCornerThrottle=<x>: lift off in the corner, to tell power oversteer from a grip problem
			FParse::Value(FCommandLine::Get(), TEXT("CarCornerThrottle="), CornerThrottle);
			C->SetInputs(CornerThrottle, 1.f, false);
			const float Lateral = FMath::Abs(C->GetMesh()->GetPhysicsAngularVelocityInRadians().Z * C->GetVelocity().Size2D()) / 980.f;
			PeakG = FMath::Max(PeakG, Lateral);
			if (PhaseT > 9.0)
			{
				SteadyG += Lateral * DeltaTime / 2.0f;     // the mean over the last 2 s
			}
		}
		if (PhaseT > 11.0)
		{
			Next(EPhase::Done);
			C->SetInputs(-1.f, 0.f, false);
			Report();
		}
		break;
	default:
		break;
	}
}

void UCarTestSubsystem::Report() const
{
	const FString Json = FString::Printf(
		TEXT("{\n  \"zero_to_60mph_s\": %.2f,\n  \"top_speed_mph\": %.1f,\n  \"stop_from_30mph_m\": %.2f,\n  \"neil_settled_mph\": %.1f,\n")
		TEXT("  \"full_lock_peak_g\": %.2f,\n  \"full_lock_steady_g\": %.2f\n}\n"),
		ZeroTo60, Top / Mph, StopDist, NeilSpeed / Mph, PeakG, SteadyG);
	UE_LOG(LogStrangeTime, Display, TEXT("CarTest: %s"), *Json.Replace(TEXT("\n"), TEXT(" ")));
	FString OutDir;
	if (FParse::Value(FCommandLine::Get(), TEXT("BenchOut="), OutDir) && !OutDir.IsEmpty())
	{
		FFileHelper::SaveStringToFile(Json, *(OutDir / TEXT("car_test.json")));
	}
}
