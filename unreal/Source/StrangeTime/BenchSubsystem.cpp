#include "BenchSubsystem.h"

#include "StrangeTime.h"
#include "Player/StrangeTimeGameMode.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "AIController.h"
#include "Components/SkeletalMeshComponent.h"
#include "GameFramework/Character.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "HAL/PlatformMisc.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "RHI.h"
#include "RenderTimer.h"
#include "UnrealClient.h"

#if PLATFORM_WINDOWS
#include "Windows/AllowWindowsPlatformTypes.h"
#include <dxgi1_4.h>
#include "Windows/HideWindowsPlatformTypes.h"
#endif

// This process's video memory use and Windows' budget for it (MB), on the adapter with the
// most video memory. 6 GB is the 2060's tight spot, so the bench watches it.
static void VideoMemoryMB(double& Used, double& Budget)
{
	Used = Budget = 0.0;
#if PLATFORM_WINDOWS
	IDXGIFactory4* Factory = nullptr;
	if (FAILED(CreateDXGIFactory1(__uuidof(IDXGIFactory4), reinterpret_cast<void**>(&Factory))))
	{
		return;
	}
	SIZE_T Best = 0;
	IDXGIAdapter1* Adapter = nullptr;
	for (UINT i = 0; Factory->EnumAdapters1(i, &Adapter) != DXGI_ERROR_NOT_FOUND; ++i)
	{
		DXGI_ADAPTER_DESC1 Desc;
		IDXGIAdapter3* Adapter3 = nullptr;
		if (SUCCEEDED(Adapter->GetDesc1(&Desc)) && Desc.DedicatedVideoMemory > Best &&
			SUCCEEDED(Adapter->QueryInterface(__uuidof(IDXGIAdapter3), reinterpret_cast<void**>(&Adapter3))))
		{
			DXGI_QUERY_VIDEO_MEMORY_INFO Info;
			if (SUCCEEDED(Adapter3->QueryVideoMemoryInfo(0, DXGI_MEMORY_SEGMENT_GROUP_LOCAL, &Info)))
			{
				Best = Desc.DedicatedVideoMemory;
				Used = Info.CurrentUsage / 1048576.0;
				Budget = Info.Budget / 1048576.0;
			}
			Adapter3->Release();
		}
		Adapter->Release();
	}
	Factory->Release();
#endif
}

namespace
{
	/** The value at fraction Q (0..1) of an already sorted array. */
	float Percentile(const TArray<float>& Sorted, float Q)
	{
		if (Sorted.Num() == 0)
		{
			return 0.f;
		}
		const int32 Index = FMath::Clamp(FMath::FloorToInt(Q * (Sorted.Num() - 1)), 0, Sorted.Num() - 1);
		return Sorted[Index];
	}

	float Mean(const TArray<float>& Values)
	{
		double Sum = 0.0;
		for (const float V : Values)
		{
			Sum += V;
		}
		return Values.Num() > 0 ? static_cast<float>(Sum / Values.Num()) : 0.f;
	}
}

bool UBenchSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	float Seconds = 0.f;
	return FParse::Value(FCommandLine::Get(), TEXT("BenchSeconds="), Seconds) && Seconds > 0.f;
}

void UBenchSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);

	FParse::Value(FCommandLine::Get(), TEXT("BenchSeconds="), BenchSeconds);
	FParse::Value(FCommandLine::Get(), TEXT("BenchWarmup="), WarmupSeconds);
	if (!FParse::Value(FCommandLine::Get(), TEXT("BenchOut="), OutDir) || OutDir.IsEmpty())
	{
		OutDir = FPaths::ProjectSavedDir() / TEXT("Bench");
	}
	FPaths::NormalizeDirectoryName(OutDir);
	FString ViewArg;
	if (FParse::Value(FCommandLine::Get(), TEXT("BenchView="), ViewArg, false))
	{
		TArray<FString> Parts;
		ViewArg.ParseIntoArray(Parts, TEXT(","));
		for (const FString& Part : Parts)
		{
			View.Add(FCString::Atod(*Part));
		}
		if (View.Num() != 5)
		{
			UE_LOG(LogStrangeTime, Error, TEXT("Bench: -BenchView wants X,Y,Z,Pitch,Yaw, got '%s'"), *ViewArg);
			View.Reset();
		}
	}

	FString PathArg;
	if (FParse::Value(FCommandLine::Get(), TEXT("BenchPath="), PathArg, false))
	{
		TArray<FString> Points;
		PathArg.ParseIntoArray(Points, TEXT(";"));
		for (const FString& Point : Points)
		{
			TArray<FString> Xyz;
			Point.ParseIntoArray(Xyz, TEXT(","));
			if (Xyz.Num() == 3)
			{
				Path.Add(FVector(FCString::Atod(*Xyz[0]), FCString::Atod(*Xyz[1]), FCString::Atod(*Xyz[2])));
			}
		}
		FParse::Value(FCommandLine::Get(), TEXT("BenchSpeed="), Speed);
		FParse::Value(FCommandLine::Get(), TEXT("BenchWalker="), WalkerClass);
		FParse::Value(FCommandLine::Get(), TEXT("BenchWalkerLook="), WalkerLook);
		if (Path.Num() < 2)
		{
			UE_LOG(LogStrangeTime, Error, TEXT("Bench: -BenchPath wants X,Y,Z;X,Y,Z;..., got '%s'"), *PathArg);
			Path.Reset();
		}
	}

	UE_LOG(LogStrangeTime, Display, TEXT("Bench: %.0f s warmup, %.0f s recording, output to %s"),
		WarmupSeconds, BenchSeconds, *OutDir);

	TickHandle = FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateUObject(this, &UBenchSubsystem::Tick));
}

void UBenchSubsystem::Deinitialize()
{
	FTSTicker::GetCoreTicker().RemoveTicker(TickHandle);
	Super::Deinitialize();
}

bool UBenchSubsystem::Tick(float DeltaTime)
{
	Elapsed += DeltaTime;
	ApplyView();

	if (Elapsed < WarmupSeconds)
	{
		return true;
	}

	if (Elapsed < WarmupSeconds + BenchSeconds)
	{
		if (SkipFrames > 0)
		{
			--SkipFrames;
			++Skipped;
			UE_LOG(LogStrangeTime, Display, TEXT("Bench: left out a screenshot frame of %.0f ms"), DeltaTime * 1000.f);
			return true;
		}
		FrameMs.Add(DeltaTime * 1000.f);
		if (DeltaTime > 0.1f)
		{
			// A hitch you'd see: say when, and which thread was busy (the last frame's times).
			UE_LOG(LogStrangeTime, Display, TEXT("Bench: frame of %.0f ms, %.1f s into the recording (game %.0f, render %.0f, gpu %.0f)"), DeltaTime * 1000.f, Elapsed - WarmupSeconds,
				FPlatformTime::ToMilliseconds(GGameThreadTime), FPlatformTime::ToMilliseconds(GRenderThreadTime), FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles()));
		}
		GpuMs.Add(FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles()));
		GameMs.Add(FPlatformTime::ToMilliseconds(GGameThreadTime));
		RenderMs.Add(FPlatformTime::ToMilliseconds(GRenderThreadTime));
		return true;
	}

	if (!bShotRequested)
	{
		bShotRequested = true;
		// One frame's GPU time per render pass, into the log (Scripts/bench.ps1 copies it out).
		if (GEngine && GetGameInstance())
		{
			GEngine->Exec(GetGameInstance()->GetWorld(), TEXT("ProfileGPU"));
		}
		FScreenshotRequest::RequestScreenshot(OutDir / TEXT("shot.png"), FParse::Param(FCommandLine::Get(), TEXT("BenchUI")), false);
		return true;
	}

	// The screenshot is saved at the end of a rendered frame: give it a few.
	if (++FramesSinceShot < 10)
	{
		return true;
	}

	WriteReport();
	FPlatformMisc::RequestExit(false, TEXT("BenchSubsystem"));
	return false;
}

void UBenchSubsystem::Mark(const FString& Name)
{
	Beats.Add({Name, FrameMs.Num()});
	// Reading the picture back and writing it out stalls the next few frames; they're the bench's own doing.
	SkipFrames = 3;
	FScreenshotRequest::RequestScreenshot(OutDir / FString::Printf(TEXT("shot-%s.png"), *Name), FParse::Param(FCommandLine::Get(), TEXT("BenchUI")), false);
	UE_LOG(LogStrangeTime, Display, TEXT("Bench: beat '%s' at %.1f s"), *Name, Elapsed - WarmupSeconds);
}

void UBenchSubsystem::ApplyView()
{
	// Every frame, so nothing can drift. With no pawn, the controller itself is the camera.
	APlayerController* PC = (View.Num() == 5 || Path.Num() >= 2) && GetGameInstance() ?
		GetGameInstance()->GetFirstLocalPlayerController() : nullptr;
	if (!PC)
	{
		return;
	}
	AActor* Camera = PC->GetPawnOrSpectator() ? static_cast<AActor*>(PC->GetPawnOrSpectator()) : PC;
	if (Path.Num() >= 2 && !WalkerClass.IsEmpty())
	{
		if (!Walker.IsValid())
		{
			SpawnWalker(PC->GetWorld());
		}
		ACharacter* W = Walker.Get();
		if (!W)
		{
			return;
		}
		// Steer for the next point; stop at the last.
		FVector Here = W->GetActorLocation();
		while (WalkerTarget < Path.Num() - 1 && FVector::Dist2D(Here, Path[WalkerTarget]) < 80.0)
		{
			++WalkerTarget;
		}
		const FVector To = (Path[WalkerTarget] - Here).GetSafeNormal2D();
		if (FVector::Dist2D(Here, Path[WalkerTarget]) > 40.0)
		{
			W->AddMovementInput(To, 1.f);
		}
		if (FMath::FloorToInt(Elapsed) != FMath::FloorToInt(Elapsed - FApp::GetDeltaTime()))
		{
			UE_LOG(LogStrangeTime, Display, TEXT("Bench: walker at %s, %.0f cm/s, heading for point %d"),
				*Here.ToCompactString(), W->GetVelocity().Size2D(), WalkerTarget);
		}
		// Over his right shoulder, a few metres back, looking where he's going.
		const FVector Fwd = (Path[WalkerTarget] - Path[WalkerTarget - 1]).GetSafeNormal2D();
		const FVector Right(-Fwd.Y, Fwd.X, 0.0);
		FVector Eye = Here - Fwd * 330.0 + Right * 110.0 + FVector(0.0, 0.0, 70.0);
		// Pulled in front of anything between him and it (a parked car, a wall), like a spring arm.
		FHitResult Hit;
		FCollisionQueryParams Ignore(TEXT("BenchCamera"), false, W);
		Ignore.AddIgnoredActor(Camera);
		if (W->GetWorld()->SweepSingleByChannel(Hit, Here + FVector(0.0, 0.0, 70.0), Eye, FQuat::Identity, ECC_Camera,
			FCollisionShape::MakeSphere(15.0f), Ignore))
		{
			Eye = Hit.Location;
		}
		Camera->SetActorLocation(Eye);
		PC->SetControlRotation((Here + Fwd * 300.0 + FVector(0.0, 0.0, 20.0) - Eye).Rotation());
	}
	else if (Path.Num() >= 2)
	{
		// Along the path at Speed; it stops at the end, looking on.
		double D = Speed * Elapsed;
		int32 I = 0;
		for (; I < Path.Num() - 2 && D > FVector::Dist(Path[I], Path[I + 1]); ++I)
		{
			D -= FVector::Dist(Path[I], Path[I + 1]);
		}
		const FVector Seg = Path[I + 1] - Path[I];
		const double T = FMath::Clamp(D / FMath::Max(Seg.Size(), 1.0), 0.0, 1.0);
		Camera->SetActorLocation(Path[I] + Seg * T);
		PC->SetControlRotation(FRotator(-3.0, FMath::RadiansToDegrees(FMath::Atan2(Seg.Y, Seg.X)), 0.0));
	}
	else
	{
		Camera->SetActorLocation(FVector(View[0], View[1], View[2]));
		PC->SetControlRotation(FRotator(View[3], View[4], 0.0));
	}
	if (!bViewLogged)
	{
		bViewLogged = true;
		UE_LOG(LogStrangeTime, Display, TEXT("Bench: camera (%s) moved to the -BenchView"), *Camera->GetName());
	}
}

void UBenchSubsystem::SpawnWalker(UWorld* World)
{
	UClass* Class = LoadClass<ACharacter>(nullptr, *WalkerClass);
	if (!World || !World->HasBegunPlay() || !Class)
	{
		if (!Class)
		{
			UE_LOG(LogStrangeTime, Error, TEXT("Bench: no character class %s"), *WalkerClass);
			WalkerClass.Reset();
		}
		return;
	}
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AdjustIfPossibleButAlwaysSpawn;
	const FRotator Facing = (Path[1] - Path[0]).GetSafeNormal2D().Rotation();
	ACharacter* W = World->SpawnActor<ACharacter>(Class, Path[0] + FVector(0.0, 0.0, 100.0), Facing, Params);
	if (!W)
	{
		UE_LOG(LogStrangeTime, Error, TEXT("Bench: couldn't spawn %s"), *WalkerClass);
		WalkerClass.Reset();
		return;
	}
	// A plain AI controller (the sample's own NPC one goes looking for smart objects).
	W->AIControllerClass = AAIController::StaticClass();
	W->SpawnDefaultController();

	// Walking, not running: the Game Animation Sample's characters read a "WantsToWalk" flag in
	// their CharacterInputState (a Blueprint struct, so its members' names carry a suffix).
	if (FStructProperty* State = FindFProperty<FStructProperty>(W->GetClass(), TEXT("CharacterInputState")))
	{
		for (TFieldIterator<FBoolProperty> It(State->Struct); It; ++It)
		{
			if (It->GetName().StartsWith(TEXT("WantsToWalk")))
			{
				It->SetPropertyValue_InContainer(State->ContainerPtrToValuePtr<void>(W), true);
			}
		}
	}

	if (!WalkerLook.IsEmpty())
	{
		if (UClass* LookClass = LoadClass<AActor>(nullptr, *WalkerLook))
		{
			AStrangeTimeGameMode::Dress(W, LookClass);
		}
		else
		{
			UE_LOG(LogStrangeTime, Error, TEXT("Bench: no actor class %s"), *WalkerLook);
		}
	}
	Walker = W;
	UE_LOG(LogStrangeTime, Display, TEXT("Bench: %s walking %d points"), *W->GetName(), Path.Num());
}

void UBenchSubsystem::WriteReport() const
{
	TArray<float> Sorted = FrameMs;
	Sorted.Sort();
	TArray<float> GpuSorted = GpuMs;
	TArray<float> GameSorted = GameMs;
	TArray<float> RenderSorted = RenderMs;
	GameSorted.Sort();
	RenderSorted.Sort();
	GpuSorted.Sort();

	int32 Under60 = 0, Over20Ms = 0;     // Over20Ms: the frames you'd feel as a stutter
	for (const float Ms : FrameMs)
	{
		Over20Ms += Ms > 20.f ? 1 : 0;
		Under60 += Ms <= 1000.f / 60.f + 0.5f ? 1 : 0;
	}

	const float AvgMs = Mean(FrameMs);
	const float P99Ms = Percentile(Sorted, 0.99f);

	FVector2D ViewportSize(0.0, 0.0);
	if (GEngine && GEngine->GameViewport)
	{
		GEngine->GameViewport->GetViewportSize(ViewportSize);
	}
	const UWorld* World = GetGameInstance() ? GetGameInstance()->GetWorld() : nullptr;
	const FString Map = World ? World->GetMapName() : FString(TEXT("?"));
	double VramUsed, VramBudget;
	VideoMemoryMB(VramUsed, VramBudget);

	// Written by hand rather than with the Json module: it's flat, and this keeps the
	// module's dependencies to the engine core.
	FString Json = FString::Printf(
		TEXT("{\n")
		TEXT("  \"map\": \"%s\",\n")
		TEXT("  \"resolution\": [%d, %d],\n")
		TEXT("  \"gpu\": \"%s\",\n")
		TEXT("  \"cpu\": \"%s\",\n")
		TEXT("  \"seconds\": %.1f,\n")
		TEXT("  \"frames\": %d,\n")
		TEXT("  \"screenshot_frames_left_out\": %d,\n")
		TEXT("  \"avg_fps\": %.1f,\n")
		TEXT("  \"low_1pct_fps\": %.1f,\n")
		TEXT("  \"frame_ms\": {\"avg\": %.2f, \"p50\": %.2f, \"p99\": %.2f, \"max\": %.2f},\n")
		TEXT("  \"gpu_ms\": {\"avg\": %.2f, \"p50\": %.2f, \"p99\": %.2f},\n")
		TEXT("  \"game_ms\": {\"avg\": %.2f, \"p99\": %.2f},\n")
		TEXT("  \"render_ms\": {\"avg\": %.2f, \"p99\": %.2f},\n")
		TEXT("  \"pct_frames_at_60\": %.1f,\n")
		TEXT("  \"pct_frames_over_20ms\": %.2f,\n")
		TEXT("  \"vram_mb\": {\"used\": %.0f, \"budget\": %.0f}\n")
		TEXT("}\n"),
		*Map.ReplaceCharWithEscapedChar(),
		FMath::RoundToInt(ViewportSize.X), FMath::RoundToInt(ViewportSize.Y),
		*FPlatformMisc::GetPrimaryGPUBrand().ReplaceCharWithEscapedChar(),
		*FPlatformMisc::GetCPUBrand().TrimStartAndEnd().ReplaceCharWithEscapedChar(),
		BenchSeconds,
		FrameMs.Num(),
		Skipped,
		AvgMs > 0.f ? 1000.f / AvgMs : 0.f,
		P99Ms > 0.f ? 1000.f / P99Ms : 0.f,
		AvgMs, Percentile(Sorted, 0.5f), P99Ms, Sorted.Num() ? Sorted.Last() : 0.f,
		Mean(GpuMs), Percentile(GpuSorted, 0.5f), Percentile(GpuSorted, 0.99f),
		Mean(GameMs), Percentile(GameSorted, 0.99f),
		Mean(RenderMs), Percentile(RenderSorted, 0.99f),
		FrameMs.Num() ? 100.f * Under60 / FrameMs.Num() : 0.f,
		FrameMs.Num() ? 100.f * Over20Ms / FrameMs.Num() : 0.f,
		VramUsed, VramBudget);

	// Each beat: the frames from its Mark to the next (or the end).
	FString BeatsJson;
	for (int32 B = 0; B < Beats.Num(); ++B)
	{
		const int32 From = Beats[B].FirstFrame;
		const int32 To = B + 1 < Beats.Num() ? Beats[B + 1].FirstFrame : FrameMs.Num();
		TArray<float> Ms, Gpu, Game, Render;
		for (int32 I = From; I < To && I < FrameMs.Num(); ++I)
		{
			Ms.Add(FrameMs[I]);
			Gpu.Add(GpuMs[I]);
			Game.Add(GameMs.IsValidIndex(I) ? GameMs[I] : 0.f);
			Render.Add(RenderMs.IsValidIndex(I) ? RenderMs[I] : 0.f);
		}
		Ms.Sort();
		BeatsJson += FString::Printf(TEXT("%s    {\"beat\": \"%s\", \"frames\": %d, \"frame_ms\": {\"avg\": %.2f, \"p99\": %.2f, \"max\": %.2f}, \"gpu_ms_avg\": %.2f, \"game_ms_avg\": %.2f, \"render_ms_avg\": %.2f}"),
			B ? TEXT(",\n") : TEXT(",\n  \"beats\": [\n"), *Beats[B].Name, Ms.Num(), Mean(Ms), Percentile(Ms, 0.99f),
			Ms.Num() ? Ms.Last() : 0.f, Mean(Gpu), Mean(Game), Mean(Render));
	}
	if (!BeatsJson.IsEmpty())
	{
		BeatsJson += TEXT("\n  ]");
	}

	const FString ReportPath = OutDir / TEXT("report.json");
	// ponytail: splice the beats in before the closing brace rather than reformat the whole Printf.
	if (!BeatsJson.IsEmpty())
	{
		Json.TrimEndInline();
		Json.LeftChopInline(1);
		Json = Json.TrimEnd() + BeatsJson + TEXT("\n}\n");
	}
	if (FFileHelper::SaveStringToFile(Json, *ReportPath))
	{
		UE_LOG(LogStrangeTime, Display, TEXT("Bench: wrote %s"), *ReportPath);
	}
	else
	{
		UE_LOG(LogStrangeTime, Error, TEXT("Bench: couldn't write %s"), *ReportPath);
	}
}
