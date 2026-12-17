#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "TyreFx.generated.h"

/**
 * What the tyres leave when they slip: skid marks (short decals laid along the wheel's path, a capped pool
 * whose oldest fade out first) and smoke (a pool of camera-facing quads in one instanced mesh; no
 * Niagara, which can't be authored from code). Both are driven by the Chaos wheels' slip and skid
 * state, and both only run near the camera. Materials: Python/make_tyre_fx.py.
 */
UCLASS(ClassGroup = (Vehicles))
class STRANGETIME_API UStrangeTyreFx : public UActorComponent
{
	GENERATED_BODY()

public:
	UStrangeTyreFx();
	virtual void BeginPlay() override;
	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

	/** Skid mark decals kept per car; past that the oldest fades out. */
	UPROPERTY(EditAnywhere, Category = "Tyres")
	int32 MaxMarks = 80;

	/** Smoke puffs per car. */
	UPROPERTY(EditAnywhere, Category = "Tyres")
	int32 MaxPuffs = 64;

	/** Nothing is made past this distance from the camera, cm. */
	UPROPERTY(EditAnywhere, Category = "Tyres")
	float Range = 6000.f;

private:
	struct FPuff
	{
		FVector Pos = FVector::ZeroVector, Vel = FVector::ZeroVector;
		float Age = 0.f, Life = 0.f, Size = 0.f, Alpha = 0.f;
		bool bLive = false;
	};

	UPROPERTY()
	TObjectPtr<class UInstancedStaticMeshComponent> Quads;
	UPROPERTY()
	TObjectPtr<class UMaterialInterface> SkidMaterial;
	UPROPERTY()
	TObjectPtr<class UDecalComponent> WarmDecal;
	UPROPERTY()
	TArray<TObjectPtr<class UDecalComponent>> Marks;      // ring: the next one to reuse is at NextMark

	TArray<FPuff> Puffs;
	int32 NextMark = 0, NextPuff = 0;
	FVector LastMark[4];
	bool bHasMark[4] = {false, false, false, false};
	float Emit[4] = {0.f, 0.f, 0.f, 0.f};
	float LogT = 0.f;
	int32 WarmLeft = -1;
	bool bNoFx = false;      // the materials are missing
	bool bLog = false;

	class UDecalComponent* MakeDecal();
	bool EnsureQuads();      // the smoke quads are made on first use, so a car that never skids costs nothing
	void LayMark(int32 Wheel, const FVector& From, const FVector& To);
	void Puff(const FVector& At, const FVector& CarVelocity, float Intensity);
};
