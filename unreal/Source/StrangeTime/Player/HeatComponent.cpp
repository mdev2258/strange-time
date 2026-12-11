#include "HeatComponent.h"

void UHeatComponent::SetHeat(int32 NewHeat)
{
	NewHeat = FMath::Clamp(NewHeat, 0, MaxHeat);
	if (NewHeat != Heat)
	{
		Heat = NewHeat;
		Unseen = 0.f;
		OnHeatChanged.Broadcast(Heat);
	}
}

void UHeatComponent::ReportCrime(int32 Severity, bool bCopSaw)
{
	if (bCopSaw)
	{
		SetHeat(Heat + Severity);
	}
	else if (Heat == 0)
	{
		Suspicion += Severity;
		if (Suspicion >= CallIn)
		{
			Suspicion = 0.f;
			SetHeat(1);
		}
	}
}

void UHeatComponent::ReportBlatant(bool bCopSaw)
{
	if (Heat == 0)
	{
		SetHeat(1);
	}
	else if (bCopSaw)
	{
		SetHeat(Heat + 1);
	}
}

void UHeatComponent::Step(float DeltaTime)
{
	Suspicion = FMath::Max(Suspicion - SuspicionFade * DeltaTime, 0.f);
	if (Heat == 0)
	{
		return;
	}
	Unseen = bCopSeesPlayer ? 0.f : Unseen + DeltaTime;
	if (Unseen >= LoseTime)
	{
		SetHeat(Heat - 1);
	}
}
