#pragma once

#include "CoreMinimal.h"
#include "../UI/LaneData.h"

/** One cheap car: where it is along its lane, and where it's going next. */
struct FTrafficState
{
	int32 Lane = 0;
	float S = 0.f;                    // cm along Lane, the middle of the car
	int32 Next = 0;                   // the lane after this one
	TArray<int32, TInlineAllocator<4>> Then;   // and after that, when there's more junction before a road
	float Speed = 0.f;                // cm/s
	float Still = 0.f;                // seconds stopped (waiting for a person doesn't count)
	int32 Junction = INDEX_NONE;      // the junction it has to itself
	int32 Exit = INDEX_NONE;          // the road lane it's crossing that junction to
	bool bStopped = false;            // has done its stop at this lane's stop line
	float Shift = 0.f;                // cm pulled over to the left, to squeeze past someone
	int32 Kind = 0;                   // body and paint, for whoever draws it
	FVector2f Pos = FVector2f::ZeroVector, Dir = FVector2f(1.f, 0.f);
};

/**
 * Traffic on the lanes (FLaneData), no physics and no UObjects, so a test can run it. Cars keep their
 * distance, slow for turns, stop at stop lines and for anyone in the way, give way, cross a junction one
 * at a time, don't enter one they can't get out of, and take turns on single lanes.
 */
class FTrafficSim
{
public:
	static constexpr float CarLength = 440.f;

	TArray<FTrafficState> Cars;       // don't add or remove directly: Spawn and Remove

	void Init(TSharedPtr<const FLaneData> InLanes);
	const FLaneData* GetLanes() const { return Lanes.Get(); }

	/** Puts a car on a road lane (not a junction link), S along it, if there's room. */
	bool Spawn(int32 Lane, float S, int32 Kind);
	void Remove(int32 Index);

	/** Drives everyone on by Dt. Both are points to stop short of (radius cm in Z): People are waited for
	 *  as long as it takes, Standing (cars left in the road) counts towards Still, so it gets given up on. */
	void Step(float Dt, TConstArrayView<FVector3f> People, TConstArrayView<FVector3f> Standing = {});

private:
	TSharedPtr<const FLaneData> Lanes;
	TArray<int32> JunctionOf;         // per lane: the junction it's part of, INDEX_NONE for a road you can wait on
	TArray<int32> Twin;               // per lane: the single lane lying on top of it, or INDEX_NONE
	TArray<int32> Holder;             // per junction: how many cars have it (0 or 1)
	TArray<TArray<int32>> OnLane;     // per lane: cars on it, rebuilt each step
	TArray<int32> Bound;              // per lane: cars on it or crossing a junction to it
	TArray<int32> Used;               // lanes with something in OnLane or Bound
	FRandomStream Rng{1337};

	void Index();
	void Release(FTrafficState& C);
	/** Picks the way on from the road lane C is on, as far as the next road long enough to wait on. */
	void Choose(FTrafficState& C);
	/** The road that way ends on. */
	int32 ExitOf(const FTrafficState& C) const { return Lanes->Lanes[C.Then.Num() ? C.Then.Last() : C.Next].Next[0]; }
	bool DeadEnd(int32 Lane) const;
	bool CanEnter(int32 Lane, int32 Self) const;
	bool TryClaim(int32 Car, float ToEnd);
	void Place(FTrafficState& C) const;
};
