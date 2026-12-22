#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "SkyCycle.generated.h"

class ADirectionalLight;
class AExponentialHeightFog;
class APostProcessVolume;
class ASkyLight;
class AWeather;
class UMaterialParameterCollection;
class USpotLightComponent;
class UMaterialInstanceDynamic;

/**
 * Day, night and the weather, live (the Godot game's sky_cycle.gd). One real second is one game
 * minute. The sun is where it really is over Portsmouth in December: up at about 08:00, 16
 * degrees at noon, gone by 16:00; at night a winter moon shows through any gaps in the cloud.
 * The weather is a little Markov chain (clear, cloudy, overcast, drizzle, rain, a downpour, fog),
 * each spell 40 minutes to 3 hours of game time, everything easing between them. Rain soaks the
 * street (the Weather actor's Wetness), which then takes hours to dry.
 *
 * It runs in any level with a Weather actor and drives what the Map's script put there: the Sun,
 * the sky dome (repainted with M_SkyCycle, see Python/make_sky_cycle.py), the Fog and the
 * exposure (its own post-process volume, over the night level's). It turns the street lamps on at
 * sunset (earlier under heavy cloud) and sets MPC_World for the street's materials: Lamps, Windows
 * (how many are lit: most at teatime, fewer after midnight), Night, Daylight, Shops, Work.
 * A level starts as it was
 * built: the day ones at noon and overcast, the night ones at ten, the wet ones raining.
 *
 * Console: st.Hour 0..24 holds the clock there (-1 lets it run), st.Weather <name> starts a spell,
 * st.SkyCycle 0 (at the start) leaves the level as built.
 */
UCLASS()
class STRANGETIME_API USkyCycle : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	/** Game time, minutes since midnight. */
	float Minutes = 12.f * 60.f;
	FName Weather = TEXT("overcast");
	float Cloud = 0.92f, Rain = 0.f, Fog = 0.25f, Wetness = 0.f;
	/** Degrees above the horizon, for anyone who wants to know. */
	float SunElevation = 0.f;

private:
	// What the light was last turned to / set to (see st.SunStep)
	FVector AppliedDir = FVector::ZeroVector;
	float AppliedAngle = -1.f;
	FVector4 LampTune = FVector4(1.0, 0.0, 0.0, 0.0);   // st.LampScale / Cone / Inner / Radius last applied
	bool bAppliedMoon = false;
public:
	/** 0 in the dark, 1 with the sun a few degrees up. */
	float Day = 1.f;

	/** Start a spell of Name; Instant: it's like that already, wet streets and all. */
	void SetWeather(FName Name, bool bInstant = false);

	/** Unit vector towards the sun (Decl -23.4) or the moon at Hours, in Unreal's axes. */
	static FVector BodyDirection(float Hours, float DeclDeg, float OffsetHours = 0.f);

	virtual bool DoesSupportWorldType(const EWorldType::Type WorldType) const override;
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Tick(float DeltaSeconds) override;
	virtual TStatId GetStatId() const override;

private:
	void Start(UWorld& InWorld);
	void GatherLamps();
	void Advance();
	void Ease(float DeltaMinutes);
	void Apply();

	TWeakObjectPtr<AWeather> WeatherActor;
	TWeakObjectPtr<ADirectionalLight> Sun;
	TWeakObjectPtr<AExponentialHeightFog> FogActor;
	TWeakObjectPtr<ASkyLight> SkyFill;
	TWeakObjectPtr<APostProcessVolume> Exposure;
	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> SkyLive;
	UPROPERTY(Transient)
	TObjectPtr<UMaterialParameterCollection> Switches;     // MPC_World
	TMap<TWeakObjectPtr<USpotLightComponent>, float> Lamps;   // and each one's full intensity
	float LampsApplied = -1.f;  // the level they were last set to (only touched when it moves)
	int32 LampLevels = -1;      // the world's level count when Lamps was gathered: World Partition streams them
	float Left = 90.f;          // game minutes till the weather changes
	FName ForcedWeather;        // the last st.Weather seen
	FRandomStream Rng{1704};
	int32 Begun = 0;            // ticks since begin play, till Start
	bool bRunning = false;
};
