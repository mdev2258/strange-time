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
	int8 Dir = 1;           // +1 along the points, -1 back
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
