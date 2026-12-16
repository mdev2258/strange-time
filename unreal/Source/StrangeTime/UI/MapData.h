#pragma once

#include "CoreMinimal.h"

struct FMapRoad
{
	FString Name;
	FString Type;
	float WidthCm = 600.f;
	int32 OneWay = 0;                 // 1: one-way along Points, -1: against, 0: both ways
	int32 Mph = 0;                    // 0: unknown
	TArray<FVector2f> Points;         // cm
};

struct FMapPoi
{
	FString Name;
	FString Kind;                     // OSM-ish: pub, atm, convenience...
	FVector2f At = FVector2f::ZeroVector;
};

struct FMapBuilding
{
	TArray<FVector2f> Ring;           // footprint, not closed
	FVector2f Centre = FVector2f::ZeroVector;
	float Radius = 0.f;               // from Centre to the farthest corner
};

/**
 * One area's roads and buildings, read from Data/<Area>.json (see Data/README.md): the minimap,
 * the big map and the GPS all draw or route over this. Axes as the levels: X east, Y south, cm,
 * the area's centre the origin.
 */
class FMapData
{
public:
	/** Cached after the first read; null if there's no such file. */
	static TSharedPtr<const FMapData> Get(const FString& Area);

	/** The area for a level: its map name says (WalmerRoad*, FrattonSouthsea*). */
	static FString AreaForMap(const FString& MapName);

	FString Area;
	TArray<FMapRoad> Roads;
	TArray<FMapBuilding> Buildings;
	TArray<FMapPoi> Pois;
	FBox2f Bounds = FBox2f(ForceInit);       // of everything above

	/** A random point on a road between Min and Max cm from Centre (to spawn people on a street). False if none found. */
	bool RandomRoadSpot(const FVector2f& Centre, float Min, float Max, FRandomStream& Rng, FVector2f& Out) const;

	/** The nearest point on any road (P itself if the area has none). */
	FVector2f NearestOnRoad(const FVector2f& P) const;

	/**
	 * The shortest way along the roads (A* over the junctions, the sat nav's): starts and ends where
	 * From and To meet the road, not at a junction. bOneWays: obey one-way streets (a car does; you
	 * on foot don't). Empty if there's no way.
	 */
	TArray<FVector2f> Route(const FVector2f& From, const FVector2f& To, bool bOneWays) const;

private:
	struct FGraph;
	const FGraph& GetGraph() const;
	mutable TSharedPtr<FGraph> Graph;        // built on first use
};
