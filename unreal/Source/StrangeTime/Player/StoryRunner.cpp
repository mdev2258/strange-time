#include "StoryRunner.h"

#include "../StrangeTime.h"
#include "../BenchSubsystem.h"
#include "HeatComponent.h"
#include "StrangeTimeGameMode.h"
#include "SwitchManager.h"
#include "../Vehicles/StrangeCar.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"

void UStoryRunner::Start(AStrangeTimeGameMode* InGame)
{
	Game = InGame;
	TickHandle = FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateUObject(this, &UStoryRunner::Tick));
}

void UStoryRunner::BeginDestroy()
{
	FTSTicker::GetCoreTicker().RemoveTicker(TickHandle);
	Super::BeginDestroy();
}

void UStoryRunner::Go(EBeat Next, const TCHAR* Why)
{
	UE_LOG(LogStrangeTime, Display, TEXT("Story: beat %d -> %d (%s)"), static_cast<int32>(Beat), static_cast<int32>(Next), Why);
	Beat = Next;
	BeatTime = 0.f;
	bMarked = false;
}

bool UStoryRunner::Tick(float DeltaTime)
{
	AStrangeTimeGameMode* GM = Game.Get();
	UWorld* World = GM ? GM->GetWorld() : nullptr;
	UBenchSubsystem* Bench = World && World->GetGameInstance() ? World->GetGameInstance()->GetSubsystem<UBenchSubsystem>() : nullptr;
	APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
	if (!Bench || !PC)
	{
		return Bench != nullptr || !World;   // no bench: nothing to script for
	}
	if (!Bench->IsRecording())
	{
		return true;   // warming up
	}
	BeatTime += DeltaTime;
	// One shot per beat, once the beat has had `Settle` seconds to show itself.
	auto Mark = [&](const TCHAR* Name, float Settle) -> bool
	{
		if (!bMarked && BeatTime >= Settle)
		{
			bMarked = true;
			Bench->Mark(Name);
			return true;
		}
		return false;
	};

	APawn* Pawn = PC->GetPawn();
	switch (Beat)
	{
	case EBeat::Start:
		if (Mark(TEXT("1-start"), 1.5f))
		{
			FTransform Parked;
			// ponytail: the nearest parked car within 60 m; the street's full of them.
			if (!Pawn || !AStrangeCar::FindParked(World, Pawn->GetActorLocation(), 6000.f, &Parked))
			{
				UE_LOG(LogStrangeTime, Error, TEXT("Story: no parked car within 60 m of the start"));
				Bench->Finish();
				return false;
			}
			Goal = Parked.GetLocation() + Parked.GetRotation().GetRightVector() * 220.0;
			Go(EBeat::Walk, TEXT("walking to the car"));
		}
		break;

	case EBeat::Walk:
		if (Pawn)
		{
			const FVector To = (Goal - Pawn->GetActorLocation()) * FVector(1.0, 1.0, 0.0);
			if (To.Size() < 150.0 || BeatTime > 40.f)
			{
				Go(EBeat::AtCar, To.Size() < 150.0 ? TEXT("there") : TEXT("gave up walking"));
				break;
			}
			PC->SetControlRotation(To.Rotation());   // the camera behind him, looking where he's going
			Pawn->AddMovementInput(To.GetSafeNormal(), 1.f);
		}
		Mark(TEXT("2-walk"), 3.f);
		break;

	case EBeat::AtCar:
		if (Mark(TEXT("3-at-car"), 0.7f))
		{
			GM->Interact(PC);   // nicks the parked car: a crime, and he's in
			Go(EBeat::Nick, TEXT("E"));
		}
		break;

	case EBeat::Nick:
		if (Mark(TEXT("4-nicked"), 2.5f))
		{
			// Somebody saw. (Heat 2 from a crime in sight; the police spawner does the rest.)
			GM->Heat->ReportCrime(2, true);
			if (AStrangeCar* Car = Cast<AStrangeCar>(PC->GetPawn()))
			{
				// Straight on down the street, at his top speed.
				Car->DriveRoute({Car->GetActorLocation(), Car->GetActorLocation() + Car->GetActorForwardVector() * 25000.f}, 1300.f);
			}
			Go(EBeat::Heat, TEXT("seen, and off"));
		}
		break;

	case EBeat::Heat:
		Mark(TEXT("5-heat"), 4.f);
		if (BeatTime > 5.f)
		{
			Go(EBeat::Chase, TEXT("chase"));
		}
		break;

	case EBeat::Chase:
		Mark(TEXT("6-chase"), 2.f);   // before the arrest fades to black
		// Wait for the arrest to run its course (they have him, black out, he wakes at the start, the stars clear):
		// Tab does nothing while he's being booked. Give up waiting after 25 s.
		if ((BeatTime > 9.f && GM->Heat->Heat == 0 && BeatTime > 12.f) || BeatTime > 25.f)
		{
			GM->Switcher->SwitchPressed();
			Go(EBeat::Switch, TEXT("Tab"));
		}
		break;

	case EBeat::Switch:
		Mark(TEXT("7-switched"), 7.f);   // the whip, the sky cam and down again take a few seconds
		if (BeatTime > 8.f)
		{
			GM->Switcher->Blackout();
			Go(EBeat::Blackout, TEXT("blackout"));
		}
		break;

	case EBeat::Blackout:
		Mark(TEXT("8-blackout"), 0.6f);
		if (BeatTime > 4.f)
		{
			Go(EBeat::Wake, TEXT("wake"));
		}
		break;

	case EBeat::Wake:
		Mark(TEXT("9-woke"), 1.5f);
		if (BeatTime > 4.f)
		{
			Go(EBeat::Done, TEXT("done"));
			Bench->Finish();
			return false;
		}
		break;

	default:
		return false;
	}
	return true;
}
