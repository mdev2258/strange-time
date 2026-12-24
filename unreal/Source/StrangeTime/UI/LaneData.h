#pragma once

#include "CoreMinimal.h"

/** The short links through a junction say which way they go; the lanes along a road are None. */
enum class ELaneTurn : uint8 { None, Straight, Left, Right, U };

struct FMapLane
{
	TArray<FVector2f> Points;         // the middle of the lane, cm, in the direction of travel
	TArray<float> Along;              // how far along each point is, cm: 0 first, the length last
	TArray<int32> Next;               // the lanes you can carry on into; never empty
	float Mph = 30.f;
	float RoomCm = 0.f;               // clear either side of the middle
	ELaneTurn Turn = ELaneTurn::None;
	bool bGiveWay = false;            // at the end
	bool bStop = false;
	bool bRoundabout = false;
	bool bSingle = false;             // no room to pass: the lane the other way lies on top of this one

	float Length() const { return Along.Num() ? Along.Last() : 0.f; }

	/** The point S cm along (clamped to the lane) and, if wanted, the way you're heading there. */
	FVector2f PointAt(float S, FVector2f* OutDir = nullptr) const;
};

/**
 * One area's traffic lanes, read from Data/<Area>.lanes.json (see Data/README.md). Left-hand
 * driving; follow a lane's Next to drive. A lane's id is its place in Lanes.
 */
class FLaneData
{
public:
	/** Cached after the first read; null if there's no such file. Area names: FMapData::AreaForMap. */
	static TSharedPtr<const FLaneData> Get(const FString& Area);

	TArray<FMapLane> Lanes;

	/**
	 * The lane nearest P, and how far along it (OutS). Heading: only lanes going within 90 degrees of
	 * it, or any if zero. INDEX_NONE if nothing is within MaxDist.
	 */
	int32 Nearest(const FVector2f& P, const FVector2f& Heading, float& OutS, float MaxDist = 2000.f) const;

	/** One of the lanes Lane carries on into, at random. */
	int32 PickNext(int32 Lane, FRandomStream& Rng) const
	{
		const TArray<int32>& N = Lanes[Lane].Next;
		return N[Rng.RandRange(0, N.Num() - 1)];
	}
};
