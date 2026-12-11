#pragma once

#include "CoreMinimal.h"
#include "Engine/DataAsset.h"
#include "CharacterProfile.generated.h"

/**
 * One of the two of them: scripts/personalities.gd as a data asset (DA_Neil, DA_Kane, made by
 * Python/make_profiles.py). Their height, build and face are shared on purpose, so they aren't here.
 * Distances are in centimetres, as everything in Unreal: the Godot numbers times 100.
 */
UCLASS(BlueprintType)
class STRANGETIME_API UCharacterProfile : public UPrimaryDataAsset
{
	GENERATED_BODY()

public:
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Who")
	FText DisplayName;

	/** The MetaHuman that wears this profile (BP_Neil, BP_Kane). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Who")
	TSoftClassPtr<AActor> Look;

	/** cm/s. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "On foot")
	float WalkSpeed = 150.f;

	/** cm/s. Neil's jog: he doesn't sprint. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "On foot")
	float SprintSpeed = 500.f;

	/** cm/s upwards. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "On foot")
	float JumpVelocity = 380.f;

	/** The railway fence: Kane goes over it like it isn't there. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "On foot")
	bool bCanClimb = false;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fighting")
	float PunchDamage = 6.f;

	/** Seconds between punches. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fighting")
	float PunchCooldown = 0.8f;

	/** 0..1: the car's engine power. The vehicle reads this (AStrangeCar::Power). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Driving", meta = (ClampMin = "0", ClampMax = "1"))
	float DrivePower = 0.6f;

	/** cm/s; 0 is no limit. Neil's 30 mph limiter is 1341: he does not speed. The vehicle reads this (AStrangeCar::SetTopSpeed). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Driving")
	float TopSpeed = 1341.f;
};
