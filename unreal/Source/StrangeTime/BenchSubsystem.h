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
 * seconds, takes a screenshot, writes report.json next to it and quits. Output goes to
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
	bool bShotRequested = false;
	int32 FramesSinceShot = 0;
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
