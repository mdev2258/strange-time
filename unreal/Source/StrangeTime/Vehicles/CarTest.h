#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "CarTest.generated.h"

/**
 * Puts an AStrangeCar in the game from the command line, possessed so the camera's behind it.
 *   -CarDrive="X,Y,Z;X,Y,Z;..." [-CarSpeed=cm/s]   drive that route (Scripts/street_path.py prints one):
 *                                                  the bench's "driving down a street"
 *   -CarTest                                       the straight-line test, on a runway it lays 5 km up:
 *                                                  0-60 mph, top speed, the stop from 30, Neil's limiter,
 *                                                  and lateral g at full lock from 45 mph.
 *                                                  Writes car_test.json next to the bench's report.json.
 *   -CarNick=X,Y                                   nick the parked car nearest that spot (cm), then drive it
 *                                                  off after 5 s, leaving the gap (use with -BenchView)
 *   -CarNickRow="X,Y,Z;X,Y,Z"                    parks one of each body (hatch, SUV, sports, pickup) in a row
 *                                                  down that route's first leg, shoots them, nicks all four,
 *                                                  shoots again (nick-before.png, nick-after.png in -BenchOut)
 * Run either through Scripts/bench.ps1 -Extra "...".
 */
UCLASS()
class STRANGETIME_API UCarTestSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override { RETURN_QUICK_DECLARE_CYCLE_STAT(UCarTestSubsystem, STATGROUP_Tickables); }

private:
	enum class EPhase : uint8 { Spawn, Launch, Stop, ToThirty, Brake, Neil, Corner, Nick, Done };
	EPhase Phase = EPhase::Spawn;
	TWeakObjectPtr<class AStrangeCar> Car;
	bool bTest = false, bDumped = false;
	double T = 0.0, PhaseT = 0.0, BestT = 0.0;
	float Best = 0.f, ZeroTo60 = 0.f, Top = 0.f, StopDist = 0.f, NeilSpeed = 0.f, PeakG = 0.f, SteadyG = 0.f;
	FVector Start = FVector::ZeroVector;
	TArray<FVector> NickRoute;
	bool bNickDriving = false;
	TObjectPtr<class ACameraActor> ChaseCam;
	float ChaseYaw = 0.f;
	int32 SkidShots = 0;
	int32 RowStage = 0;
	FVector RowCentre = FVector::ZeroVector;
	void NickRow(UWorld* World);

	bool SpawnCar(UWorld* World);
	void Next(EPhase P) { Phase = P; PhaseT = 0.0; }
	void Report() const;
};
