#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "MapData.h"
#include "MapUI.generated.h"

class UBigMap;
class UMinimap;

/** A mission or job start, a copper: a coloured dot on the radar and the big map. */
struct FMapBlip
{
	FVector2f At = FVector2f::ZeroVector;
	FLinearColor Colour = FLinearColor::White;
	FString Letter;          // inside the dot on the big map
	FString Name;            // when you hover over it
	bool bFlash = false;     // red and blue, like the coppers
};

/**
 * What the radar and the big map share (the Godot game's minimap.gd state): the mission's waypoint
 * and your own (dropped on the big map), the sat-nav route to whichever is active, and the blips.
 * It keeps the routes up to date as you move; the radar and big map just draw them.
 *
 *   UMapUI* UI = World->GetSubsystem<UMapUI>();
 *   UI->SetMissionWaypoint(FVector2f(x, y));   // level cm; yellow route. Unset it with {}.
 *   UI->Blips.Add({...});
 *   UI->ToggleBigMap();                        // the M key: pauses the game, Esc / M gets back
 *
 * Quick looks without a HUD: st.Minimap 1 (radar bottom left), st.BigMap 1, st.Waypoint x y | off.
 */
UCLASS()
class STRANGETIME_API UMapUI : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	virtual bool DoesSupportWorldType(const EWorldType::Type WorldType) const override;
	virtual void Tick(float DeltaSeconds) override;
	virtual TStatId GetStatId() const override;

	TArray<FMapBlip> Blips;

	void SetMissionWaypoint(TOptional<FVector2f> At);
	/** Snapped to the nearest road. */
	void SetUserWaypoint(TOptional<FVector2f> At);
	TOptional<FVector2f> GetUserWaypoint() const { return UserWaypoint; }

	/** Yours if you've set one, else the mission's. */
	TOptional<FVector2f> ActiveWaypoint() const { return UserWaypoint ? UserWaypoint : MissionWaypoint; }
	const TArray<FVector2f>& ActiveRoute() const { return UserWaypoint ? UserRoute : MissionRoute; }
	FLinearColor ActiveColour() const;
	TOptional<FVector2f> GetMissionWaypoint() const { return MissionWaypoint; }

	void ToggleBigMap();
	bool IsBigMapOpen() const { return BigMap != nullptr; }

	TSharedPtr<const FMapData> GetData() const;

	/** Where the player is (level cm) and which way the camera looks (unit vector). False with no player. */
	static bool GetViewer(const UWorld* World, FVector2f& Pos, FVector2f& Fwd);

	/** The radar tells us when you're driving, which decides whether routes obey one-ways. */
	TWeakObjectPtr<const UMinimap> Radar;

private:
	void RefreshRoutes();

	TOptional<FVector2f> MissionWaypoint, UserWaypoint;
	TArray<FVector2f> MissionRoute, UserRoute;
	double NextRefresh = 0.0;

	UPROPERTY(Transient)
	TObjectPtr<UMinimap> Minimap;
	UPROPERTY(Transient)
	TObjectPtr<UBigMap> BigMap;
};
