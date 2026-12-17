#include "TyreFx.h"

#include "ChaosWheeledVehicleMovementComponent.h"
#include "Components/DecalComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "GameFramework/Pawn.h"
#include "Kismet/GameplayStatics.h"
#include "Materials/MaterialInterface.h"
#include "Camera/PlayerCameraManager.h"
#include "UObject/ConstructorHelpers.h"
#include "../StrangeTime.h"

namespace
{
	// Chaos's slip and skid magnitudes are cm/s of the tyre sliding on the road: a hard stop or a handbrake turn is a few
	// hundred, an easy corner none.
	constexpr float SlipStart = 100.f;      // the least that leaves anything
	constexpr float SlipFull = 500.f;       // all of it
	constexpr float MarkEvery = 40.f;       // cm of road per decal
	constexpr float MarkFade = 14.f;        // s before a mark starts to fade, and how long the fade takes
	constexpr float MarkFadeLen = 6.f;
}

UStrangeTyreFx::UStrangeTyreFx()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.TickGroup = TG_PostPhysics;    // after Chaos has stepped the wheels
}

void UStrangeTyreFx::BeginPlay()
{
	Super::BeginPlay();
	bLog = FParse::Param(FCommandLine::Get(), TEXT("CarFxLog"));
}

bool UStrangeTyreFx::EnsureQuads()
{
	if (Quads)
	{
		return true;
	}
	if (bNoFx)
	{
		return false;
	}
	SkidMaterial = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Vehicles/Strange/M_SkidMark.M_SkidMark"));
	UMaterialInterface* Smoke = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Vehicles/Strange/M_TyreSmoke.M_TyreSmoke"));
	UStaticMesh* Plane = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane"));
	if (!SkidMaterial || !Smoke || !Plane)
	{
		UE_LOG(LogStrangeTime, Warning, TEXT("TyreFx: no skid/smoke materials (run Python/make_tyre_fx.py); no tyre effects"));
		bNoFx = true;
		SetComponentTickEnabled(false);
		return false;
	}
	Quads = NewObject<UInstancedStaticMeshComponent>(GetOwner(), TEXT("TyreSmoke"));
	Quads->SetStaticMesh(Plane);
	Quads->SetMaterial(0, Smoke);
	Quads->NumCustomDataFloats = 1;
	Quads->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Quads->SetCastShadow(false);
	Quads->SetMobility(EComponentMobility::Movable);
	Quads->SetUsingAbsoluteLocation(true);
	Quads->SetUsingAbsoluteRotation(true);
	Quads->SetUsingAbsoluteScale(true);
	Quads->bDisableCollision = true;
	Quads->SetCanEverAffectNavigation(false);
	Quads->CastShadow = false;
	Quads->bAffectDynamicIndirectLighting = false;
	Quads->RegisterComponent();
	Puffs.SetNum(MaxPuffs);
	for (int32 I = 0; I < MaxPuffs; ++I)
	{
		Quads->AddInstance(FTransform(FRotator::ZeroRotator, FVector(0.f, 0.f, -100000.f), FVector::ZeroVector));
		Quads->SetCustomDataValue(I, 0, 0.f, false);
	}
	return true;
}

UDecalComponent* UStrangeTyreFx::MakeDecal()
{
	UDecalComponent* D = NewObject<UDecalComponent>(GetOwner());
	D->SetDecalMaterial(SkidMaterial);
	D->DecalSize = FVector(8.f, 11.f, 20.f);
	D->SetUsingAbsoluteLocation(true);
	D->SetUsingAbsoluteRotation(true);
	D->SetUsingAbsoluteScale(true);
	D->SetWorldLocation(FVector(0.f, 0.f, -100000.f));
	D->SetFadeScreenSize(0.002f);
	D->RegisterComponent();
	return D;
}

void UStrangeTyreFx::LayMark(int32 Wheel, const FVector& From, const FVector& To)
{
	const FVector Along = (To - From).GetSafeNormal2D();
	if (Along.IsNearlyZero())
	{
		return;
	}
	// Decals are made as they are needed, up to MaxMarks; after that the oldest is moved to the front.
	UDecalComponent* D;
	if (Marks.Num() < MaxMarks)
	{
		D = MakeDecal();
		Marks.Add(D);
	}
	else
	{
		D = Marks[NextMark];
		if (!D || !IsValid(D))
		{
			D = Marks[NextMark] = MakeDecal();      // one that faded out and was destroyed
		}
	}
	// Projects down, wide across the tyre, long along the road: local X down, Z along.
	D->DecalSize = FVector(8.f, 11.f, (To - From).Size2D() * 0.5f + 4.f);
	D->SetWorldLocationAndRotation((From + To) * 0.5f, FRotationMatrix::MakeFromXZ(FVector(0.f, 0.f, -1.f), Along).Rotator());
	D->MarkRenderStateDirty();
	D->SetFadeOut(MarkFade, MarkFadeLen, false);
	if (Marks.Num() >= MaxMarks)
	{
		NextMark = (NextMark + 1) % Marks.Num();
		// The next one to be reused starts fading now, so a full pool never pops a mark out of nothing.
		if (UDecalComponent* Old = Marks[NextMark])
		{
			if (IsValid(Old))
			{
				Old->SetFadeOut(0.f, 1.5f, false);
			}
		}
	}
}

void UStrangeTyreFx::Puff(const FVector& At, const FVector& CarVelocity, float Intensity)
{
	FPuff& P = Puffs[NextPuff];
	NextPuff = (NextPuff + 1) % Puffs.Num();
	P.Pos = At + FVector(FMath::FRandRange(-15.f, 15.f), FMath::FRandRange(-15.f, 15.f), 12.f);
	P.Vel = CarVelocity * 0.25f + FVector(FMath::FRandRange(-40.f, 40.f), FMath::FRandRange(-40.f, 40.f), FMath::FRandRange(40.f, 90.f));
	P.Age = 0.f;
	P.Life = FMath::FRandRange(1.1f, 1.9f);
	P.Size = FMath::FRandRange(0.7f, 1.2f);
	P.Alpha = 0.55f * Intensity;
	P.bLive = true;
}

void UStrangeTyreFx::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);
	const APawn* Car = Cast<APawn>(GetOwner());
	UChaosWheeledVehicleMovementComponent* V = Car ? Cast<UChaosWheeledVehicleMovementComponent>(Car->GetMovementComponent()) : nullptr;
	APlayerCameraManager* Cam = UGameplayStatics::GetPlayerCameraManager(this, 0);
	if (!V || !Cam)
	{
		return;
	}
	const FVector CamAt = Cam->GetCameraLocation();
	const bool bNear = FVector::DistSquared(CamAt, Car->GetActorLocation()) < FMath::Square(Range);
	const FVector Velocity = Car->GetVelocity();
	LogT += DeltaTime;

	// First use of a material compiles its shaders and pipelines: a hitch of a second or more mid-skid. So the first car
	// near the camera draws a decal and a puff once, under itself, for a few frames, and parks them again.
	static bool bWarmedUp = false;
	if (bNear && !bWarmedUp && EnsureQuads())
	{
		const FVector Under = Car->GetActorLocation();
		if (WarmLeft < 0)
		{
			WarmLeft = 8;
			WarmDecal = MakeDecal();
		}
		WarmDecal->SetWorldLocationAndRotation(Under, FRotationMatrix::MakeFromXZ(FVector(0.f, 0.f, -1.f), Car->GetActorForwardVector()).Rotator());
		WarmDecal->MarkRenderStateDirty();
		Quads->UpdateInstanceTransform(0, FTransform(FRotationMatrix::MakeFromZ(CamAt - Under).Rotator(), Under + FVector(0.f, 0.f, 40.f), FVector(0.3f)), true, false, true);
		Quads->SetCustomDataValue(0, 0, 0.02f, false);
		Quads->MarkRenderStateDirty();
		if (--WarmLeft == 0)
		{
			bWarmedUp = true;
			WarmDecal->DestroyComponent();
			WarmDecal = nullptr;
			Quads->UpdateInstanceTransform(0, FTransform(FRotator::ZeroRotator, FVector(0.f, 0.f, -100000.f), FVector::ZeroVector), true, false, true);
			Quads->SetCustomDataValue(0, 0, 0.f, false);
			Quads->MarkRenderStateDirty();
		}
		return;
	}
	for (int32 W = 0; W < V->GetNumWheels() && W < 4; ++W)
	{
		const FWheelStatus& S = V->GetWheelState(W);
		const float Slide = FMath::Max(S.bIsSlipping ? FMath::Abs(S.SlipMagnitude) : 0.f, S.bIsSkidding ? FMath::Abs(S.SkidMagnitude) : 0.f);
		const float Intensity = S.bInContact && bNear ? FMath::Clamp((Slide - SlipStart) / (SlipFull - SlipStart), 0.f, 1.f) : 0.f;
		if (bLog && LogT > 0.25f && (S.bIsSlipping || S.bIsSkidding))
		{
			UE_LOG(LogStrangeTime, Display, TEXT("TyreFx: wheel %d slip %d %.0f skid %d %.0f -> %.2f"), W, S.bIsSlipping, S.SlipMagnitude, S.bIsSkidding, S.SkidMagnitude, Intensity);
		}
		if (Intensity <= 0.f)
		{
			bHasMark[W] = false;
			Emit[W] = 0.f;
			continue;
		}
		if (!EnsureQuads())      // the first slide makes the smoke quads (any car, not just the one the warm-up used)
		{
			return;
		}
		if (!bHasMark[W])
		{
			LastMark[W] = S.ContactPoint;
			bHasMark[W] = true;
		}
		else if (FVector::Dist2D(LastMark[W], S.ContactPoint) > MarkEvery)
		{
			LayMark(W, LastMark[W], S.ContactPoint);
			LastMark[W] = S.ContactPoint;
		}
		Emit[W] += DeltaTime * 30.f * Intensity;
		for (; Emit[W] >= 1.f; Emit[W] -= 1.f)
		{
			Puff(S.ContactPoint, Velocity, Intensity);
		}
	}
	if (LogT > 0.25f)
	{
		LogT = 0.f;
	}

	if (!Quads)
	{
		return;
	}
	// The puffs: drift up and out, grow, fade; every quad faces the camera.
	bool bAny = false;
	for (int32 I = 0; I < Puffs.Num(); ++I)
	{
		FPuff& P = Puffs[I];
		if (!P.bLive)
		{
			continue;
		}
		P.Age += DeltaTime;
		bAny = true;
		const float T = P.Age / P.Life;
		if (T >= 1.f)
		{
			P.bLive = false;
			Quads->UpdateInstanceTransform(I, FTransform(FRotator::ZeroRotator, FVector(0.f, 0.f, -100000.f), FVector::ZeroVector), true, false, true);
			Quads->SetCustomDataValue(I, 0, 0.f, false);
			continue;
		}
		P.Vel *= FMath::Max(0.f, 1.f - 1.6f * DeltaTime);
		P.Pos += P.Vel * DeltaTime;
		const float Size = (35.f + 110.f * FMath::Sqrt(T)) * P.Size * 0.01f;       // the plane is 100 cm
		const float Alpha = P.Alpha * FMath::Min(T * 8.f, 1.f) * FMath::Square(1.f - T);
		Quads->UpdateInstanceTransform(I, FTransform(FRotationMatrix::MakeFromZ(CamAt - P.Pos).Rotator(), P.Pos, FVector(Size)), true, false, true);
		Quads->SetCustomDataValue(I, 0, Alpha, false);
	}
	if (bAny)
	{
		Quads->MarkRenderStateDirty();
	}
}
