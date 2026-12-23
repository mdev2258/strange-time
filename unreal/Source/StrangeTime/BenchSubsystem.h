#pragma once

#include "CoreMinimal.h"
#include "Containers/Ticker.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "BenchSubsystem.generated.h"

/**
 * The bench: lets Claude (or a script) see the game without looking at the screen.
 *
 * Launch the game with -BenchSeconds=N and it waits -BenchWarmup seconds (default 5,
 * for shaders and streaming to settle), records every frame's time and GPU time for N
 * seconds, takes a screenshot, writes report.json next to it and quits. The few frames a beat's
 * screenshot stalls are left out of the numbers (Mark). Output goes to
 * -BenchOut=<dir>, or Saved/Bench if that's not given. -BenchView=X,Y,Z,Pitch,Yaw (cm, degrees)
 * puts the camera there instead of at the PlayerStart. -BenchPath="X,Y,Z;X,Y,Z;..." with
 * -BenchSpeed=<cm/s> moves it along that line instead (from the start of the warmup, looking
 * the way it goes), to bench running or driving. With -BenchWalker=<character class> as well, a
 * character walks the path instead (an AI steering it point to point, walking, not running) and
 * the camera follows it over the shoulder; -BenchWalkerLook=<actor class> dresses it (a MetaHuman,
 * attached to the character's hidden mesh and copying its pose). Without -BenchSeconds it does nothing.
 *
 * Scripts/bench.ps1 runs it.
 */
UCLASS()
class STRANGETIME_API UBenchSubsystem : public UGameInstanceSubsystem
{
	GENERATED_BODY()

public:
	/** The -BenchWalker, once spawned (the police chase it under -Police=). */
	class ACharacter* GetWalker() const { return Walker.Get(); }

	/** Story runs (-Story=): true once the warmup is over and frames are being recorded. */
	bool IsRecording() const { return Elapsed >= WarmupSeconds && Elapsed < WarmupSeconds + BenchSeconds; }

	/** Starts a named beat: takes shot-<Name>.png now, and report.json gets the frame times from here to the next Mark. */
	void Mark(const FString& Name);

	/** Ends the recording now (the final shot.png, then it quits). */
	void Finish() { BenchSeconds = FMath::Max(Elapsed - WarmupSeconds, 0.f); }

	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;

private:
	bool Tick(float DeltaTime);
	void WriteReport() const;
	void ApplyView();

	FTSTicker::FDelegateHandle TickHandle;
	FString OutDir;
	float WarmupSeconds = 5.f;
	float BenchSeconds = 0.f;
	float Elapsed = 0.f;
	TArray<float> FrameMs;
	TArray<float> GpuMs;
	TArray<float> GameMs;
	TArray<float> RenderMs;     // the render thread's frame (GRenderThreadTime): what visible primitive counts cost
	bool bShotRequested = false;
	struct FBeat { FString Name; int32 FirstFrame; };
	TArray<FBeat> Beats;
	int32 FramesSinceShot = 0;
	int32 SkipFrames = 0;         // left to leave out: a beat's screenshot stalls them
	int32 Skipped = 0;
	TArray<double> View;          // X, Y, Z, Pitch, Yaw, or empty
	TArray<FVector> Path;         // -BenchPath, or empty
	double Speed = 0.0;           // cm/s along Path
	bool bViewLogged = false;
	FString WalkerClass;          // -BenchWalker, or empty
	FString WalkerLook;           // -BenchWalkerLook, or empty
	TWeakObjectPtr<class ACharacter> Walker;
	int32 WalkerTarget = 1;       // the Path point it's heading for

	void SpawnWalker(UWorld* World);
};
