#include "BenchSubsystem.h"

#include "StrangeTime.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "HAL/PlatformMisc.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "RHI.h"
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
		FrameMs.Add(DeltaTime * 1000.f);
		GpuMs.Add(FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles()));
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
		FScreenshotRequest::RequestScreenshot(OutDir / TEXT("shot.png"), false, false);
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
	if (Path.Num() >= 2)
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

void UBenchSubsystem::WriteReport() const
{
	TArray<float> Sorted = FrameMs;
	Sorted.Sort();
	TArray<float> GpuSorted = GpuMs;
	GpuSorted.Sort();

	int32 Under60 = 0;
	for (const float Ms : FrameMs)
	{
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
	const FString Json = FString::Printf(
		TEXT("{\n")
		TEXT("  \"map\": \"%s\",\n")
		TEXT("  \"resolution\": [%d, %d],\n")
		TEXT("  \"gpu\": \"%s\",\n")
		TEXT("  \"cpu\": \"%s\",\n")
		TEXT("  \"seconds\": %.1f,\n")
		TEXT("  \"frames\": %d,\n")
		TEXT("  \"avg_fps\": %.1f,\n")
		TEXT("  \"low_1pct_fps\": %.1f,\n")
		TEXT("  \"frame_ms\": {\"avg\": %.2f, \"p50\": %.2f, \"p99\": %.2f, \"max\": %.2f},\n")
		TEXT("  \"gpu_ms\": {\"avg\": %.2f, \"p50\": %.2f, \"p99\": %.2f},\n")
		TEXT("  \"pct_frames_at_60\": %.1f,\n")
		TEXT("  \"vram_mb\": {\"used\": %.0f, \"budget\": %.0f}\n")
		TEXT("}\n"),
		*Map.ReplaceCharWithEscapedChar(),
		FMath::RoundToInt(ViewportSize.X), FMath::RoundToInt(ViewportSize.Y),
		*FPlatformMisc::GetPrimaryGPUBrand().ReplaceCharWithEscapedChar(),
		*FPlatformMisc::GetCPUBrand().TrimStartAndEnd().ReplaceCharWithEscapedChar(),
		BenchSeconds,
		FrameMs.Num(),
		AvgMs > 0.f ? 1000.f / AvgMs : 0.f,
		P99Ms > 0.f ? 1000.f / P99Ms : 0.f,
		AvgMs, Percentile(Sorted, 0.5f), P99Ms, Sorted.Num() ? Sorted.Last() : 0.f,
		Mean(GpuMs), Percentile(GpuSorted, 0.5f), Percentile(GpuSorted, 0.99f),
		FrameMs.Num() ? 100.f * Under60 / FrameMs.Num() : 0.f,
		VramUsed, VramBudget);

	const FString ReportPath = OutDir / TEXT("report.json");
	if (FFileHelper::SaveStringToFile(Json, *ReportPath))
	{
		UE_LOG(LogStrangeTime, Display, TEXT("Bench: wrote %s"), *ReportPath);
	}
	else
	{
		UE_LOG(LogStrangeTime, Error, TEXT("Bench: couldn't write %s"), *ReportPath);
	}
}
