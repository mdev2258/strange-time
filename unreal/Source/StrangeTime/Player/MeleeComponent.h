#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "MeleeComponent.generated.h"

DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FOnHurt, float, Damage);
DECLARE_DYNAMIC_MULTICAST_DELEGATE(FOnKnockedOut);
/** Whoever a punch connected with. */
DECLARE_MULTICAST_DELEGATE_OneParam(FOnPunchLanded, AActor* /*Victim*/);

/**
 * Fists and health, from character.gd's _punch() and take_hit(). Put it on any pawn (the
 * player's, a hostile NPC) and call Punch(); everything else with a UMeleeComponent in
 * range, in front of the puncher, takes the hit. At zero health it refills and says it was
 * knocked out (the game decides what that means). Distances are centimetres.
 *
 * Not wired into the game mode yet: no input, and no animation (the Game Animation Sample
 * has no punch). UCharacterProfile's PunchDamage and PunchCooldown are what to set here.
 */
UCLASS(ClassGroup = "Strange Time", meta = (BlueprintSpawnableComponent))
class STRANGETIME_API UMeleeComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fighting")
	float PunchDamage = 10.f;

	/** Seconds between punches. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fighting")
	float PunchCooldown = 0.6f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fighting")
	float PunchRange = 190.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Health")
	float MaxHealth = 100.f;

	UPROPERTY(BlueprintReadWrite, Category = "Health")
	float Health = 100.f;

	/** Missions: never drop below this (scripted fights). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Health")
	float MinHealth = 0.f;

	UPROPERTY(BlueprintAssignable)
	FOnHurt OnHurt;

	UPROPERTY(BlueprintAssignable)
	FOnKnockedOut OnKnockedOut;

	FOnPunchLanded OnPunchLanded;

	UMeleeComponent() { bWantsInitializeComponent = true; }

	virtual void InitializeComponent() override { Health = MaxHealth; }

	/** Throws a punch. False if the last one was too recent. */
	UFUNCTION(BlueprintCallable, Category = "Fighting")
	bool Punch();

	/** FromDir: the way the blow was going, flat and normalised; he's knocked that way. */
	UFUNCTION(BlueprintCallable, Category = "Fighting")
	void TakeHit(float Damage, FVector FromDir);

private:
	double NextPunchTime = 0.0;
};
