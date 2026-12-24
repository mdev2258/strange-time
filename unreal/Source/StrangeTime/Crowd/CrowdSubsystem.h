#pragma once

#include "CoreMinimal.h"
#include "MassEntityConfigAsset.h"
#include "MassEntityTypes.h"
#include "Subsystems/WorldSubsystem.h"
#include "CrowdSubsystem.generated.h"

class FMapData;

/** A line of pavement, cm: its middle, 1 m from the kerb beside one side of a road. */
struct FCrowdPath
{
	TArray<FVector2f> Pts;
	TArray<float> Cum;       // distance to each point
	TArray<FVector2f> Out;   // at each point, the step that moves 1 cm away from the road (mitred)
	float Length = 0.f;

	/** The point S cm along and Lat cm further from the road, and the way the path runs there. */
	FVector2f At(float S, FVector2f& Dir, float Lat = 0.f) const;
};

/** A place a person can be put: every 4 m along every path. */
struct FCrowdSample
{
	FVector2f P;
	int32 Path;
	float S;
	float Weight;    // busy streets more
};

/**
 * The pavement crowd (M4): up to MaxAgents Mass entities walking the pavements around the player,
 * thicker on the busy roads (Albert Road, the primaries), thinner at 3 am and in the rain. Game
 * worlds with map data, and only in the game itself, with -Crowd=<n> or with `st.Crowd <n>`:
 * a bench of something else isn't charged for people.
 *
 * Everyone is within Spawn ring of the player: fill 8-140 m at first, replace the ones left
 * 170 m behind at 90-140 m. Each walks one side of one road back and forth (no junction choices yet).
 * Mass draws them: the UEFN mannequin (ACrowdPed) inside about 25 m, a dark instanced cylinder
 * further out.
 */
UCLASS()
class STRANGETIME_API UCrowdSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	virtual bool DoesSupportWorldType(const EWorldType::Type WorldType) const override;
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Tick(float DeltaSeconds) override;
	virtual TStatId GetStatId() const override;

	TArray<FCrowdPath> Paths;
	float GroundZ = 6.f;     // the pavement's height

	int32 NumAgents() const { return Agents.Num(); }
	int32 MaxAgents = 200;

	/** Where everyone is (radius in Z), for the traffic to stop for. */
	void GetPeople(TArray<FVector3f>& Out) const;
	/** Share of the busiest there is out now: the hour and the rain. */
	float Density() const;

private:
	bool IsWanted();
	void BuildPaths(const FMapData& Data);
	void BuildConfig();
	void Cull(const FVector2f& Origin, int32 Want);
	void Fill(const FVector2f& Origin, int32 Want);

	UPROPERTY()
	FMassEntityConfig Config;

	TArray<FCrowdSample> Samples;
	TArray<FMassEntityHandle> Agents;
	FRandomStream Rng{4242};
	float Accum = 0.f;
	double NextLog = 0.0;
	int32 Mode = -2;         // -2 not asked yet, 0 off, 1 on
	bool bBuilt = false;
};
