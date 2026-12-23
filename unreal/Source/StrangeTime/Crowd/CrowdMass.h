#pragma once

#include "CoreMinimal.h"
#include "MassEntityQuery.h"
#include "MassEntityTraitBase.h"
#include "MassEntityTypes.h"
#include "MassProcessor.h"
#include "CrowdMass.generated.h"

/** Where a crowd member is on its pavement path (UCrowdSubsystem::Paths). */
USTRUCT()
struct FCrowdWalkFragment : public FMassFragment
{
	GENERATED_BODY()

	int32 Path = INDEX_NONE;
	float S = 0.f;          // cm along the path
	float Speed = 130.f;    // cm/s
	float Lat = 0.f;        // cm from the middle of the pavement, away from the road
	float Jitter = 0.f;     // 0-1: where in their lane they keep
	int8 Dir = 1;           // +1 along the points, -1 back

	// Two lanes, one each way, on the house side of the middle: the kerb has the bins and lamp posts.
	float Lane() const { return Dir > 0 ? 45.f + 20.f * Jitter : -8.f + 8.f * Jitter; }
};

/** A crowd member: a transform that walks a path. The visualisation trait is added next to it. */
UCLASS()
class STRANGETIME_API UCrowdWalkerTrait : public UMassEntityTraitBase
{
	GENERATED_BODY()

public:
	virtual void BuildTemplate(FMassEntityTemplateBuildContext& BuildContext, const UWorld& World) const override;
};

/** Walks every FCrowdWalkFragment along its path, turning round at the ends. */
UCLASS()
class STRANGETIME_API UCrowdWalkProcessor : public UMassProcessor
{
	GENERATED_BODY()

public:
	UCrowdWalkProcessor();

protected:
	virtual void ConfigureQueries(const TSharedRef<FMassEntityManager>& EntityManager) override;
	virtual void Execute(FMassEntityManager& EntityManager, FMassExecutionContext& Context) override;

	FMassEntityQuery Query;
};
