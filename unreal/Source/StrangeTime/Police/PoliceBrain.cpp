#include "PoliceBrain.h"

#include "../Player/MeleeComponent.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"

void UPoliceBrain::BeginPlay()
{
	Super::BeginPlay();
	if (UMeleeComponent* M = GetOwner()->FindComponentByClass<UMeleeComponent>())
	{
		M->MaxHealth = M->Health = 50.f;
		M->OnKnockedOut.AddDynamic(this, &UPoliceBrain::KnockedOut);
	}
	if (ACharacter* C = Cast<ACharacter>(GetOwner()))
	{
		C->GetCharacterMovement()->MaxWalkSpeed = RunSpeed;
	}
}

void UPoliceBrain::KnockedOut()
{
	DownLeft = DownTime;
	Arrest = 0.f;
}

void UPoliceBrain::TargetKnockedOut()
{
	TargetDownUntil = GetWorld()->GetTimeSeconds() + 8.0;
}

void UPoliceBrain::TickComponent(float Dt, ELevelTick Tick, FActorComponentTickFunction* Fn)
{
	Super::TickComponent(Dt, Tick, Fn);
	ACharacter* Me = Cast<ACharacter>(GetOwner());
	AActor* T = Target.Get();
	if (!Me)
	{
		return;
	}
	if (DownLeft > 0.f)
	{
		DownLeft -= Dt;
		return;
	}
	if (!T)
	{
		return;
	}
	if (BoundTarget != T)
	{
		BoundTarget = T;
		if (UMeleeComponent* TM = T->FindComponentByClass<UMeleeComponent>())
		{
			TM->OnKnockedOut.AddUniqueDynamic(this, &UPoliceBrain::TargetKnockedOut);
		}
	}

	const FVector To = (T->GetActorLocation() - Me->GetActorLocation()) * FVector(1.0, 1.0, 0.0);
	const double D = To.Size();
	if (D > 1.0)
	{
		Me->SetActorRotation(FMath::RInterpTo(Me->GetActorRotation(), To.Rotation(), Dt, 10.f));
	}
	if (D < ArrestRange)
	{
		if (UMeleeComponent* M = Me->FindComponentByClass<UMeleeComponent>())
		{
			M->Punch();
		}
		const bool bDown = GetWorld()->GetTimeSeconds() < TargetDownUntil;
		const bool bCornered = T->GetVelocity().Size2D() < 100.f;
		if (bDown || bCornered)
		{
			Arrest += Dt;
			if (Arrest >= ArrestTime)
			{
				Arrest = 0.f;
				OnArrested.Broadcast(Me, T);
			}
		}
		else
		{
			Arrest = FMath::Max(Arrest - 2.f * Dt, 0.f);
		}
	}
	else
	{
		Arrest = FMath::Max(Arrest - 2.f * Dt, 0.f);
	}
	if (D > 120.0)
	{
		Me->AddMovementInput(To / D, 1.f);
	}
}
