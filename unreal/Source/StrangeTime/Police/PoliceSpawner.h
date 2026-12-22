#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "PoliceSpawner.generated.h"

class ACharacter;
class UHeatComponent;
class UPoliceBrain;

DECLARE_MULTICAST_DELEGATE_OneParam(FOnPlayerArrested, AActor* /*Target*/);

/**
 * The police (the officer-keeping half of wanted_manager.gd). Game worlds only. Keeps 2 officers
 * per heat level around the player, spawned 38-50 m away on a road and out of sight where it can
 * manage, and removes any left more than 110 m behind. Each tick-fifth it sets the heat's
 * bCopSeesPlayer from line of sight: an upright officer within 35 m who can see the player.
 * Whatever an officer arrests, OnArrested fires and nothing else happens: the game mode decides.
 *
 * The heat is the game mode's UHeatComponent (found each time; no component, no police). Officers
 * are the Game Animation Sample's character (the game mode's Character) in a uniform
 * (/Game/Characters/Police/BP_CopWalter and BP_CopJorge in turn, else Kane's look), with UPoliceBrain and UMeleeComponent.
 *
 * Bench: -Police=<n> puts n officers chasing the -BenchWalker, heat or not.
 */
UCLASS()
class STRANGETIME_API UPoliceSpawner : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	virtual bool DoesSupportWorldType(const EWorldType::Type WorldType) const override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual TStatId GetStatId() const override;

	FOnPlayerArrested OnArrested;

	/** Chase this instead of the player's pawn. */
	TWeakObjectPtr<AActor> TargetOverride;

	TArray<TWeakObjectPtr<ACharacter>> Officers;

	static constexpr float SightRange = 3500.f;
	static constexpr float WitnessRange = 3000.f;
	static constexpr float SpawnMin = 3800.f;
	static constexpr float SpawnMax = 5000.f;
	static constexpr float DespawnRange = 11000.f;

	/** What the heat is told: someone sees the player. (The test calls this.) */
	static void ApplySight(UHeatComponent* Heat, bool bSeen);

private:
	ACharacter* SpawnOfficer(const FVector2f& At, AActor* Target);
	UClass* OfficerClass(AActor* Target) const;
	ACharacter* MakeBody(UClass* Class, const FVector& Pos, const FRotator& Rot);
	void PreWarm(AActor* Target);
	void Arrested(AActor* Officer, AActor* Target);

	/** An officer made early (hidden, parked) so the first real one doesn't hitch. */
	UPROPERTY()
	TObjectPtr<ACharacter> Spare;
	bool bWarmed = false;
	int32 Bodies = FMath::RandRange(0, 1);   // the faces take turns; which one goes first (on the spare) is a toss

	/** Loaded at the level's start and kept: see OnWorldBeginPlay. */
	UPROPERTY()
	TArray<TObjectPtr<UObject>> Held;

	FRandomStream Rng{1234};
	double NextSpawn = 0.0;
	double NextSight = 0.0;
	int32 BenchCount = 0;
	bool bBenchDone = false;
};
