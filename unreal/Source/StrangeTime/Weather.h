#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Weather.generated.h"

class UMaterialInstance;
class UMaterialInstanceDynamic;

/**
 * The weather, live: Wetness blends the street's surfaces from dry to wet.
 *
 * Each of Wet is a wet surface (made by Python/make_area_level.py) whose parent is the dry one;
 * the parameters it overrides are what rain changes (darker, glossier, flatter normals). At
 * BeginPlay both the dry and the wet one are swapped everywhere for one shared dynamic instance,
 * and Wetness lerps its parameters between them. The console's st.Wetness overrides Wetness
 * (st.Wetness -1 hands it back), so the bench can try any weather on any level.
 *
 * Rain is the falling rain: streaks in RainMaterial on two cylinders round the camera (4 and
 * 9 m out, 20 m tall), the material lit by the scene so it shows under lamps and fades in the dark.
 */
UCLASS()
class STRANGETIME_API AWeather : public AActor
{
	GENERATED_BODY()

public:
	AWeather();

	/** 0 dry, 1 soaked. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Weather", meta = (ClampMin = 0, ClampMax = 1))
	float Wetness = 0.f;

	/** The wet surfaces, each a child of the dry one it wets. */
	UPROPERTY(EditAnywhere, Category = "Weather")
	TArray<TObjectPtr<UMaterialInstance>> Wet;

	/** 0 none, 1 a downpour. st.Rain overrides it like st.Wetness. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Weather", meta = (ClampMin = 0, ClampMax = 1))
	float Rain = 0.f;

	/** The falling rain: a material with a "Rain" parameter, drawn on sheets round the camera. */
	UPROPERTY(EditAnywhere, Category = "Weather")
	TObjectPtr<UMaterialInterface> RainMaterial;

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

private:
	struct FBlend
	{
		TArray<TTuple<FName, float, float>> Scalars;            // name, dry, wet
		TArray<TTuple<FName, FLinearColor, FLinearColor>> Vectors;
	};

	void Apply(float W);

	UPROPERTY(Transient)
	TArray<TObjectPtr<UMaterialInstanceDynamic>> Live;         // one per Wet, same order
	TArray<FBlend> Blends;
	float Applied = -1.f;

	// Rain: two open cylinders (near and far) that follow the camera, streaks in their material.
	UPROPERTY(VisibleAnywhere, Category = "Weather")
	TArray<TObjectPtr<class UStaticMeshComponent>> RainSheets;
	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> RainLive;
	float RainApplied = -1.f;
};
