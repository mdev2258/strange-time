#pragma once

#include "CoreMinimal.h"
#include "Containers/Ticker.h"
#include "UObject/Object.h"
#include "StoryRunner.generated.h"

class AStrangeTimeGameMode;

/**
 * The M3 done-when run, played by a script: Neil walks out of Neil_Start to the nearest parked
 * car, nicks it (a crime), is seen (heat), drives off with the police after him, Tab-switches to
 * Kane, and blacks out. Started by `-Story=m3` (on top of -BenchSeconds), it waits for the bench's
 * warmup, then marks each beat on the bench (a shot, and its own frame times in report.json) and
 * ends the recording when the last beat is done.
 */
UCLASS()
class UStoryRunner : public UObject
{
	GENERATED_BODY()

public:
	void Start(AStrangeTimeGameMode* InGame);
	virtual void BeginDestroy() override;

private:
	enum class EBeat : uint8 { Start, Walk, AtCar, Nick, Heat, Chase, Switch, Blackout, Wake, Done };

	bool Tick(float DeltaTime);
	void Go(EBeat Next, const TCHAR* Why);

	TWeakObjectPtr<AStrangeTimeGameMode> Game;
	FTSTicker::FDelegateHandle TickHandle;
	EBeat Beat = EBeat::Start;
	float BeatTime = 0.f;
	bool bMarked = false;
	FVector Goal = FVector::ZeroVector;
};
