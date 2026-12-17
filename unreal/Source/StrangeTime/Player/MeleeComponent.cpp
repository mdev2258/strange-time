#include "MeleeComponent.h"

#include "EngineUtils.h"
#include "GameFramework/Character.h"

bool UMeleeComponent::Punch()
{
	UWorld* World = GetWorld();
	AActor* Me = GetOwner();
	if (!World || !Me || World->GetTimeSeconds() < NextPunchTime)
	{
		return false;
	}
	NextPunchTime = World->GetTimeSeconds() + PunchCooldown;

	const FVector Forward = Me->GetActorForwardVector().GetSafeNormal2D();
	// ponytail: scans every pawn per punch; fine for a street's worth of people, use an overlap if it ever isn't.
	for (TActorIterator<APawn> It(World); It; ++It)
	{
		UMeleeComponent* Target = *It != Me ? It->FindComponentByClass<UMeleeComponent>() : nullptr;
		if (!Target)
		{
			continue;
		}
		const FVector To = (It->GetActorLocation() - Me->GetActorLocation()) * FVector(1.0, 1.0, 0.0);
		const double D = To.Size();
		if (D < PunchRange && (D < 30.0 || FVector::DotProduct(Forward, To / D) > 0.35))
		{
			Target->TakeHit(PunchDamage, Forward);
			OnPunchLanded.Broadcast(*It);
		}
	}
	return true;
}

void UMeleeComponent::TakeHit(float Damage, FVector FromDir)
{
	Health = FMath::Max(Health - Damage, MinHealth);
	if (ACharacter* Character = Cast<ACharacter>(GetOwner()))
	{
		Character->LaunchCharacter(FromDir * 500.0 + FVector(0.0, 0.0, 200.0), true, true);
	}
	OnHurt.Broadcast(Damage);
	if (Health <= 0.f)
	{
		Health = MaxHealth;
		OnKnockedOut.Broadcast();
	}
}
