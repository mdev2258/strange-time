#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "HeatComponent.generated.h"

DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FOnHeatChanged, int32, Heat);

/**
 * The wanted level ("heat"), 0 to 3, from wanted_manager.gd. It belongs to the BODY, not the
 * personality: Kane kicks off, you switch to Neil, and the police come for Neil. So there's one,
 * on the game mode.
 *
 * With no police about, crimes only add suspicion (a punch-up is 1, knocking someone flying with
 * a car is 2); it fades, and someone calls the police once it reaches CallIn. Once they're after
 * you, a crime only adds heat if an officer saw it. Out of sight of them for LoseTime seconds
 * drops a level.
 *
 * Not here yet: the police themselves (spawning, chasing, arrests). Whatever does that tells this
 * component when an officer can see the player (Step's bCopSeesPlayer) and who saw a crime.
 */
UCLASS(ClassGroup = "Strange Time", meta = (BlueprintSpawnableComponent))
class STRANGETIME_API UHeatComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UHeatComponent() { PrimaryComponentTick.bCanEverTick = true; }

	static constexpr int32 MaxHeat = 3;

	UPROPERTY(BlueprintReadOnly, Category = "Heat")
	int32 Heat = 0;

	UPROPERTY(BlueprintReadOnly, Category = "Heat")
	float Suspicion = 0.f;

	/** Seconds unseen to drop one level. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Heat")
	float LoseTime = 12.f;

	/** Suspicion that gets the police called when there are none about. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Heat")
	float CallIn = 3.f;

	/** Suspicion lost per second. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Heat")
	float SuspicionFade = 1.f / 25.f;

	/** Set while an officer can see the player (the police's job); without it, heat cools. */
	UPROPERTY(BlueprintReadWrite, Category = "Heat")
	bool bCopSeesPlayer = false;

	UPROPERTY(BlueprintAssignable)
	FOnHeatChanged OnHeatChanged;

	/** Severity 1-2 or so. bCopSaw: an officer is near enough to have witnessed it. */
	UFUNCTION(BlueprintCallable, Category = "Heat")
	void ReportCrime(int32 Severity, bool bCopSaw);

	/** Straight to a star, witnesses or not (nicking a police car). */
	UFUNCTION(BlueprintCallable, Category = "Heat")
	void ReportBlatant(bool bCopSaw);

	/** Cools off and fades suspicion. TickComponent calls it. */
	void Step(float DeltaTime);

	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override
	{
		Super::TickComponent(DeltaTime, TickType, ThisTickFunction);
		Step(DeltaTime);
	}

	/** Straight to this many stars (missions, tests). */
	void SetHeat(int32 NewHeat);

	/** Heat gone: the police let it go (after an arrest, say). */
	void Clear() { SetHeat(0); Suspicion = 0.f; Unseen = 0.f; }

private:
	float Unseen = 0.f;
};
