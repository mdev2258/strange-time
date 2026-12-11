#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "PoliceBrain.generated.h"

DECLARE_MULTICAST_DELEGATE_TwoParams(FOnOfficerArrested, AActor* /*Officer*/, AActor* /*Target*/);

/**
 * A bobby on foot (police.gd): put it on a Game Animation Sample character (with an AI controller
 * and a UMeleeComponent) and it runs at Target, punches while adjacent, and nicks them once it
 * has had hold of them for ArrestTime. It only nicks someone who is down (knocked out within the
 * last few seconds) or cornered (standing still): a runner just gets chased and punched.
 * Arrest means OnArrested and nothing else; the game mode decides what happens next.
 * Knocked out itself, it lies there for DownTime. Faster than Neil, slower than Kane.
 *
 * Not here: patrolling (officers only exist while someone's wanted, so they always have a target).
 */
UCLASS(ClassGroup = "Strange Time")
class STRANGETIME_API UPoliceBrain : public UActorComponent
{
	GENERATED_BODY()

public:
	UPoliceBrain() { PrimaryComponentTick.bCanEverTick = true; }

	TWeakObjectPtr<AActor> Target;
	FOnOfficerArrested OnArrested;

	float RunSpeed = 560.f;       // cm/s
	float ArrestTime = 1.2f;
	float ArrestRange = 160.f;
	float DownTime = 20.f;

	bool IsDown() const { return DownLeft > 0.f; }

	virtual void BeginPlay() override;
	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

private:
	UFUNCTION()
	void KnockedOut();
	UFUNCTION()
	void TargetKnockedOut();

	float Arrest = 0.f;
	float DownLeft = 0.f;
	double TargetDownUntil = 0.0;
	TWeakObjectPtr<AActor> BoundTarget;
};
