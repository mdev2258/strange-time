#pragma once

#include "CoreMinimal.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "GameFramework/Actor.h"
#include "CrowdPed.generated.h"

class USkeletalMeshComponent;

/**
 * The far bodies' instances, kept out of Lumen and the global distance field: 200 moving shapes in
 * both cost about 1 ms a frame, for bounce light nobody can see off a person.
 */
UCLASS()
class STRANGETIME_API UCrowdFarBodies : public UInstancedStaticMeshComponent
{
	GENERATED_BODY()

public:
	UCrowdFarBodies()
	{
		bAffectDistanceFieldLighting = false;
		bAffectDynamicIndirectLighting = false;
	}
};

/**
 * What a crowd member looks like when it's close (Mass swaps it in under about 25 m and back to a
 * plain instanced shape beyond): the UEFN mannequin on a looping walk. No movement of its own:
 * Mass sets the actor's transform every frame.
 */
UCLASS(NotBlueprintable)
class STRANGETIME_API ACrowdPed : public AActor
{
	GENERATED_BODY()

public:
	ACrowdPed();
	virtual void BeginPlay() override;

	UPROPERTY()
	TObjectPtr<USkeletalMeshComponent> Mesh;
};
