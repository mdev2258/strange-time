#include "CrowdMass.h"

#include "CrowdSubsystem.h"

#include "Engine/World.h"
#include "MassActorSubsystem.h"
#include "MassCommonFragments.h"
#include "MassCommonTypes.h"
#include "MassEntityTemplateRegistry.h"
#include "MassExecutionContext.h"

void UCrowdWalkerTrait::BuildTemplate(FMassEntityTemplateBuildContext& BuildContext, const UWorld&) const
{
	BuildContext.AddFragment<FTransformFragment>();
	BuildContext.AddFragment<FCrowdWalkFragment>();
	BuildContext.AddFragment<FMassActorFragment>();   // the visualisation wants somewhere to put the actor
}

UCrowdWalkProcessor::UCrowdWalkProcessor()
	: Query(*this)
{
	bAutoRegisterWithProcessingPhases = true;
	ExecutionFlags = (int32)EProcessorExecutionFlags::Standalone | (int32)EProcessorExecutionFlags::Client;
	ExecutionOrder.ExecuteInGroup = UE::Mass::ProcessorGroupNames::Movement;
}

void UCrowdWalkProcessor::ConfigureQueries(const TSharedRef<FMassEntityManager>&)
{
	Query.AddRequirement<FCrowdWalkFragment>(EMassFragmentAccess::ReadWrite);
	Query.AddRequirement<FTransformFragment>(EMassFragmentAccess::ReadWrite);
}

void UCrowdWalkProcessor::Execute(FMassEntityManager&, FMassExecutionContext& Execution)
{
	const UCrowdSubsystem* Crowd = Execution.GetWorld() ? Execution.GetWorld()->GetSubsystem<UCrowdSubsystem>() : nullptr;
	if (!Crowd)
	{
		return;
	}
	Query.ForEachEntityChunk(Execution, [Crowd](FMassExecutionContext& Context)
	{
		const TArrayView<FCrowdWalkFragment> Walks = Context.GetMutableFragmentView<FCrowdWalkFragment>();
		const TArrayView<FTransformFragment> Transforms = Context.GetMutableFragmentView<FTransformFragment>();
		const float Dt = Context.GetDeltaTimeSeconds();
		for (FMassExecutionContext::FEntityIterator It = Context.CreateEntityIterator(); It; ++It)
		{
			FCrowdWalkFragment& W = Walks[It];
			const FCrowdPath* Path = Crowd->Paths.IsValidIndex(W.Path) ? &Crowd->Paths[W.Path] : nullptr;
			if (!Path)
			{
				continue;
			}
			W.S += W.Dir * W.Speed * Dt;
			if (W.S >= Path->Length) { W.S = Path->Length; W.Dir = -1; }
			else if (W.S <= 0.f)     { W.S = 0.f;          W.Dir = 1; }
			W.Lat = FMath::FInterpConstantTo(W.Lat, W.Lane(), Dt, 60.f);   // at a path's end, step across, don't jump
			FVector2f Dir;
			const FVector2f P = Path->At(W.S, Dir, W.Lat);
			FTransform& T = Transforms[It].GetMutableTransform();
			T.SetTranslation(FVector(P.X, P.Y, Crowd->GroundZ));
			const float Yaw = FMath::RadiansToDegrees(FMath::Atan2(Dir.Y * W.Dir, Dir.X * W.Dir));
			T.SetRotation(FRotator(0.0, Yaw, 0.0).Quaternion());
		}
	});
}
