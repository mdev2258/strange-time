#pragma once

#include "CoreMinimal.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Subsystems/WorldSubsystem.h"
#include "TrafficSim.h"
#include "../Vehicles/StrangeCar.h"
#include "TrafficSubsystem.generated.h"

class UBoxComponent;

/** The moving cars of one body and paint. Its own class so nicking doesn't take them for parked ones. */
UCLASS()
class STRANGETIME_API UTrafficBodies : public UInstancedStaticMeshComponent
{
	GENERATED_BODY()
};

/** A traffic car, for whoever takes it over. */
struct FTrafficCar
{
	EStrangeBody Body = EStrangeBody::Hatch;
	UMaterialInterface* Paint = nullptr;   // M_carpaint_0..7
	FTransform At;                         // on the road, nose along +X
	float Speed = 0.f;                     // cm/s
};

/**
 * Cheap traffic (M4): up to MaxCars instanced cars driving the area's lanes (FTrafficSim) round the
 * player, the parked cars' meshes and paint, no physics. Thinner at 3 am, like the crowd. The few
 * nearest the player are solid. In the game only, or with -Traffic=<n> or `st.Traffic <n>`.
 *
 * To turn one into a real car: Peek says what's there, Take says it and removes it.
 */
UCLASS()
class STRANGETIME_API UTrafficSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	virtual bool DoesSupportWorldType(const EWorldType::Type WorldType) const override;
	virtual void Tick(float DeltaSeconds) override;
	virtual TStatId GetStatId() const override;

	/** The nearest traffic car with its middle within Radius cm of At (on the ground plane). */
	bool Peek(const FVector& At, float Radius, FTrafficCar& Out) const;
	/** The same, and it's gone from the traffic: it's yours. */
	bool Take(const FVector& At, float Radius, FTrafficCar& Out);

	int32 MaxCars = 200;

private:
	bool IsWanted();
	bool Start();
	void Populate(const FVector2f& Origin, const FVector2f& Forward, int32 Want);
	void Draw(float DeltaSeconds);
	void MoveBoxes();
	int32 Find(const FVector& At, float Radius) const;
	void Fill(int32 Car, FTrafficCar& Out) const;

	FTrafficSim Sim;

	/** Road lanes long enough to start a car on: the lane and its middle. */
	TArray<TPair<int32, FVector2f>> Starts;

	UPROPERTY()
	TObjectPtr<AActor> Holder;
	UPROPERTY()
	TArray<TObjectPtr<UTrafficBodies>> Bodies;       // body * 8 + paint
	UPROPERTY()
	TArray<TObjectPtr<UBoxComponent>> Boxes;         // what makes the nearest cars solid

	FRandomStream Rng{2024};
	float Accum = 1.f;
	double NextLog = 0.0;
	double StepSeconds = 0.0;
	int32 Steps = 0;
	int32 Room = 0;           // the most the area's roads can take without seizing up
	int32 Mode = -2;          // -2 not asked yet, 0 off, 1 on
};
