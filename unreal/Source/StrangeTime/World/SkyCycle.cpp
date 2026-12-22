#include "SkyCycle.h"

#include "../Weather.h"

#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/DirectionalLight.h"
#include "Components/SpotLightComponent.h"
#include "Components/SkyLightComponent.h"
#include "Engine/ExponentialHeightFog.h"
#include "Engine/SkyLight.h"
#include "Engine/SpotLight.h"
#include "Engine/PostProcessVolume.h"
#include "Engine/StaticMesh.h"
#include "Engine/StaticMeshActor.h"
#include "EngineUtils.h"
#include "HAL/IConsoleManager.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialParameterCollection.h"
#include "Materials/MaterialParameterCollectionInstance.h"

static TAutoConsoleVariable<float> CVarHour(TEXT("st.Hour"), -1.f,
	TEXT("Hold the clock at this hour, 0 to 24 (12.5 is half twelve). -1: let it run."));
static TAutoConsoleVariable<FString> CVarWeather(TEXT("st.Weather"), TEXT(""),
	TEXT("Start a spell of weather, as if it had been doing it for a while, and hold it: clear, cloudy, "
		 "overcast, drizzle, rain, downpour, fog. Empty: let it change."));

static TAutoConsoleVariable<float> CVarSunStep(TEXT("st.SunStep"), 0.25f,
	TEXT("Degrees the sun (or moon) must move before the light is turned to follow; 0 turns it every frame. Every turn re-renders the virtual shadow maps."));
// Lamp pool tuning without a level rebuild (0 = as built): scale of the intensity, outer and inner cone
// angle in degrees, attenuation radius in cm.
static TAutoConsoleVariable<float> CVarLampScale(TEXT("st.LampScale"), 4.f, TEXT("Street lamp intensity multiplier on the built value (Fratton was built at 4000 lm)."));
static TAutoConsoleVariable<float> CVarLampCone(TEXT("st.LampCone"), 50.f, TEXT("Street lamp outer cone angle, degrees (0 as built)."));
static TAutoConsoleVariable<float> CVarLampInner(TEXT("st.LampInner"), 10.f, TEXT("Street lamp inner cone angle, degrees (0 as built)."));
static TAutoConsoleVariable<float> CVarLampRadius(TEXT("st.LampRadius"), 1800.f, TEXT("Street lamp attenuation radius, cm (0 as built)."));

// The look pass's dials, neutral by default: tuned from a bench's -Exec, then baked in below.
static TAutoConsoleVariable<float> CVarLookSun(TEXT("st.LookSun"), 1.f, TEXT("Sun (and moon) intensity multiplier."));
static TAutoConsoleVariable<float> CVarLookSky(TEXT("st.LookSky"), 1.f, TEXT("Sky dome brightness multiplier (the sky light follows it)."));
static TAutoConsoleVariable<float> CVarLookFill(TEXT("st.LookFill"), 1.f, TEXT("Sky light multiplier: the light the dome casts, not how it looks."));
static TAutoConsoleVariable<float> CVarLookWarm(TEXT("st.LookWarm"), 0.f, TEXT("0..1: takes the blue out of the sky's light (not the sky), as a camera's white balance does."));
static TAutoConsoleVariable<float> CVarLookBlue(TEXT("st.LookBlue"), 0.f, TEXT("0..1: a deeper blue clear sky."));
static TAutoConsoleVariable<float> CVarLookWhite(TEXT("st.LookWhite"), 6500.f, TEXT("White balance under a clear daytime sky, K: higher is warmer."));
static TAutoConsoleVariable<float> CVarLookFog(TEXT("st.LookFog"), 1.f, TEXT("Haze density multiplier."));
static TAutoConsoleVariable<float> CVarLookBias(TEXT("st.LookBias"), 0.f, TEXT("Exposure bias by day, stops, on top of the usual."));
static TAutoConsoleVariable<float> CVarLookContrast(TEXT("st.LookContrast"), 1.f, TEXT("Colour grading contrast by day."));
static TAutoConsoleVariable<float> CVarLookSaturation(TEXT("st.LookSaturation"), 1.f, TEXT("Colour grading saturation by day."));

static TAutoConsoleVariable<int32> CVarSkyCycle(TEXT("st.SkyCycle"), 1,
	TEXT("0: leave the level's sky, sun and weather as built (for A/B benches). Read at the start of play."));

namespace
{
constexpr float Lat = 50.8f;
constexpr float SunDecl = -23.4f;      // December
constexpr float SolarNoon = 11.93f;    // GMT, at Portsmouth's longitude
constexpr float MoonDecl = 22.f;       // a high winter full moon
constexpr float SunLux = 18.75f;       // sky_cycle.gd's sun energy to lux: overcast noon is the M2 levels' 1.5
constexpr float MoonLux = 0.15f;       // a clear full moon (the night level's was 0.03 behind cloud)
constexpr float NightEV = 3.f;         // the night level's exposure, EV100: a lamp-lit street

struct FSpell
{
	float Cloud, Rain, Fog;
	TArray<TPair<FName, int32>> Next;  // what comes after, and how likely
};

const TMap<FName, FSpell>& Spells()
{
	static const TMap<FName, FSpell> S = {
		{TEXT("clear"), {0.1f, 0.f, 0.1f, {{TEXT("cloudy"), 3}, {TEXT("clear"), 1}, {TEXT("fog"), 1}}}},
		{TEXT("cloudy"), {0.55f, 0.f, 0.15f, {{TEXT("clear"), 2}, {TEXT("overcast"), 3}, {TEXT("cloudy"), 1}}}},
		{TEXT("overcast"), {0.92f, 0.f, 0.25f, {{TEXT("cloudy"), 2}, {TEXT("drizzle"), 3}, {TEXT("rain"), 1}}}},
		{TEXT("drizzle"), {0.96f, 0.2f, 0.4f, {{TEXT("overcast"), 2}, {TEXT("rain"), 2}}}},
		{TEXT("rain"), {1.f, 0.55f, 0.4f, {{TEXT("drizzle"), 2}, {TEXT("downpour"), 1}, {TEXT("overcast"), 1}}}},
		{TEXT("downpour"), {1.f, 1.f, 0.55f, {{TEXT("rain"), 3}}}},
		{TEXT("fog"), {0.95f, 0.f, 1.f, {{TEXT("cloudy"), 2}, {TEXT("overcast"), 1}}}},
	};
	return S;
}

// Godot's smoothstep: works with From > To too.
float Smooth(float From, float To, float X)
{
	const float S = FMath::Clamp((X - From) / (To - From), 0.f, 1.f);
	return S * S * (3.f - 2.f * S);
}

// sky_cycle.gd's sky colours (sRGB) made linear and scaled to the M2 levels' sky: [zenith, horizon].
FLinearColor Lin(float R, float G, float B, float K = 9.f)
{
	return FLinearColor(FMath::Pow(R, 2.2f), FMath::Pow(G, 2.2f), FMath::Pow(B, 2.2f)) * K;
}
const FLinearColor Night[2] = {Lin(0.012f, 0.016f, 0.035f), Lin(0.05f, 0.06f, 0.09f)};
const FLinearColor Dusk[2] = {Lin(0.09f, 0.1f, 0.17f), Lin(0.55f, 0.36f, 0.26f)};
const FLinearColor DayCol[2] = {Lin(0.26f, 0.4f, 0.66f), Lin(0.62f, 0.7f, 0.8f)};
// Under cloud: make_area_level.py's overcast and night skies, which were tuned by eye.
const FLinearColor GreyDay[2] = {FLinearColor(0.48f, 0.52f, 0.58f) * 3.f, FLinearColor(0.76f, 0.79f, 0.83f) * 3.f};
// Hour of day -> how many windows are lit (1: the usual night share), shops open, the industrial
// estates working (shutters up and offices lit from half seven till half five).
const TArray<FVector2f> WindowsCurve = {{0.f, 0.7f}, {1.f, 0.4f}, {2.f, 0.2f}, {5.5f, 0.2f}, {7.f, 0.9f}, {9.f, 0.5f},
	{15.5f, 0.9f}, {17.f, 1.5f}, {22.f, 1.3f}, {24.f, 0.7f}};
const TArray<FVector2f> ShopsCurve = {{0.f, 0.12f}, {5.f, 0.05f}, {7.f, 0.3f}, {9.f, 0.75f}, {17.5f, 0.7f}, {19.f, 0.35f},
	{22.f, 0.2f}, {24.f, 0.12f}};
const TArray<FVector2f> WorkCurve = {{0.f, 0.03f}, {6.5f, 0.05f}, {7.5f, 0.6f}, {8.5f, 1.f}, {16.5f, 1.f}, {17.5f, 0.45f},
	{19.f, 0.12f}, {24.f, 0.03f}};

float Curve(const TArray<FVector2f>& Points, float Hours)
{
	for (int32 i = 0; i + 1 < Points.Num(); ++i)
	{
		if (Hours <= Points[i + 1].X)
		{
			const float S = FMath::Clamp((Hours - Points[i].X) / (Points[i + 1].X - Points[i].X), 0.f, 1.f);
			return FMath::Lerp(Points[i].Y, Points[i + 1].Y, S * S * (3.f - 2.f * S));
		}
	}
	return Points.Last().Y;
}

const FLinearColor GreyNight[2] = {FLinearColor(0.06f, 0.06f, 0.07f) * 1.5f, FLinearColor(0.5f, 0.33f, 0.2f) * 1.5f};
}

FVector USkyCycle::BodyDirection(float Hours, float DeclDeg, float OffsetHours)
{
	const double Phi = FMath::DegreesToRadians(Lat);
	const double Dec = FMath::DegreesToRadians(DeclDeg);
	const double H = FMath::DegreesToRadians(15.0 * (Hours - SolarNoon - OffsetHours));
	const double E = FMath::Asin(FMath::Sin(Phi) * FMath::Sin(Dec) + FMath::Cos(Phi) * FMath::Cos(Dec) * FMath::Cos(H));
	const double Az = FMath::Atan2(FMath::Sin(H), FMath::Cos(H) * FMath::Sin(Phi) - FMath::Tan(Dec) * FMath::Cos(Phi)) + PI;
	// Azimuth from north, clockwise; X east, Y south, Z up.
	return FVector(FMath::Sin(Az) * FMath::Cos(E), -FMath::Cos(Az) * FMath::Cos(E), FMath::Sin(E));
}

bool USkyCycle::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}

TStatId USkyCycle::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(USkyCycle, STATGROUP_Tickables);
}

void USkyCycle::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	Begun = 1;          // set up on the second tick: the command line's -ExecCmds run after the first
}

void USkyCycle::Start(UWorld& InWorld)
{
	TActorIterator<AWeather> W(&InWorld);
	if (!W || CVarSkyCycle.GetValueOnGameThread() == 0)
	{
		return;     // not one of ours (the bench greybox, a test map)
	}
	WeatherActor = *W;
	if (TActorIterator<ADirectionalLight> It(&InWorld); It)
	{
		Sun = *It;
	}
	if (TActorIterator<AExponentialHeightFog> It(&InWorld); It)
	{
		FogActor = *It;
	}

	if (TActorIterator<ASkyLight> It(&InWorld); It)
	{
		SkyFill = *It;
	}

	Switches = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/World/MPC_World.MPC_World"));

	// The level as it was built: a dim sun means the night level, rain on means the wet one.
	if (Sun.IsValid() && Sun->GetLightComponent()->Intensity < 0.5f)
	{
		Minutes = 22.f * 60.f;
	}
	SetWeather(WeatherActor->Rain > 0.f ? FName(TEXT("rain")) : FName(TEXT("overcast")), true);
	Wetness = FMath::Max(Wetness, WeatherActor->Wetness);

	// The sky dome, repainted with M_SkyCycle (its photographed sky taken from the level's).
	UMaterialInterface* SkyMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/World/M_SkyCycle.M_SkyCycle"));
	for (TActorIterator<AStaticMeshActor> It(&InWorld); It && SkyMat; ++It)
	{
		UStaticMeshComponent* C = It->GetStaticMeshComponent();
		if (C->GetStaticMesh() && C->GetStaticMesh()->GetName() == TEXT("SM_SkySphere"))
		{
			UMaterialInterface* Old = C->GetMaterial(0);
			SkyLive = UMaterialInstanceDynamic::Create(SkyMat, this);
			UTexture* Tex = nullptr;
			float Bright = 0.f;
			if (Old && Old->GetTextureParameterValue(TEXT("Sky"), Tex) && Old->GetScalarParameterValue(TEXT("Brightness"), Bright))
			{
				SkyLive->SetTextureParameterValue(TEXT("Sky"), Tex);
				SkyLive->SetScalarParameterValue(TEXT("Brightness"), Bright);
			}
			C->SetMaterial(0, SkyLive);
			break;
		}
	}
	if (!SkyLive)
	{
		UE_LOG(LogTemp, Warning, TEXT("SkyCycle: no sky dome or no M_SkyCycle (run Python/make_sky_cycle.py): the sky won't change"));
	}

	// Exposure: auto, but held at the night level's as it gets dark (auto would lift the night
	// into a green dusk). Over the night level's own volume.
	Exposure = InWorld.SpawnActor<APostProcessVolume>();
	Exposure->bUnbound = true;
	Exposure->Priority = 100.f;
	FPostProcessSettings& S = Exposure->Settings;
	S.bOverride_AutoExposureMethod = S.bOverride_AutoExposureBias = true;
	S.bOverride_AutoExposureMinBrightness = S.bOverride_AutoExposureMaxBrightness = true;
	S.AutoExposureMethod = AEM_Histogram;

	bRunning = true;
	Apply();
	UE_LOG(LogTemp, Log, TEXT("SkyCycle: %02d:%02d, %s"), int32(Minutes / 60.f), int32(FMath::Fmod(Minutes, 60.f)),
		*Weather.ToString());
}

// The street lamps: every spot light in the level (ponytail: the area levels have no others; the
// Map tags them StreetLamp if that changes). Gathered again whenever a streamed cell comes or goes.
void USkyCycle::GatherLamps()
{
	LampLevels = GetWorld()->GetLevels().Num();
	for (auto It = Lamps.CreateIterator(); It; ++It)
	{
		if (!It.Key().IsValid())
		{
			It.RemoveCurrent();
		}
	}
	for (TActorIterator<ASpotLight> It(GetWorld()); It; ++It)
	{
		USpotLightComponent* C = CastChecked<USpotLightComponent>(It->GetLightComponent());
		if (!Lamps.Contains(C))
		{
			Lamps.Add(C, C->Intensity);
		}
	}
}

void USkyCycle::SetWeather(FName Name, bool bInstant)
{
	const FSpell* S = Spells().Find(Name);
	if (!S)
	{
		UE_LOG(LogTemp, Warning, TEXT("SkyCycle: no such weather: %s"), *Name.ToString());
		return;
	}
	Weather = Name;
	Left = Rng.FRandRange(40.f, 180.f);
	if (bInstant)
	{
		Cloud = S->Cloud;
		Rain = S->Rain;
		Fog = S->Fog;
		if (Rain > 0.f)
		{
			Wetness = 1.f;
		}
	}
}

void USkyCycle::Advance()
{
	const FSpell& S = Spells()[Weather];
	int32 Total = 0;
	for (const auto& [Name, N] : S.Next)
	{
		Total += N;
	}
	int32 Pick = Rng.RandRange(1, Total);
	for (const auto& [Name, N] : S.Next)
	{
		if ((Pick -= N) <= 0)
		{
			SetWeather(Name);
			return;
		}
	}
}

// Drift towards the weather over a quarter of an hour; wet up in rain, dry out slowly (slower
// still at night: it's December).
void USkyCycle::Ease(float Dm)
{
	const FSpell& S = Spells()[Weather];
	const float K = FMath::Clamp(Dm / 15.f, 0.f, 1.f);
	Cloud = FMath::Lerp(Cloud, S.Cloud, K);
	Rain = FMath::Lerp(Rain, S.Rain, K);
	Fog = FMath::Lerp(Fog, S.Fog, K);
	if (Rain > 0.05f)
	{
		Wetness = FMath::Min(1.f, Wetness + Rain * Dm / 8.f);
	}
	else
	{
		Wetness = FMath::Max(0.f, Wetness - Dm * (SunElevation > 0.f ? 1.f : 0.4f) / 300.f);
	}
}

void USkyCycle::Tick(float DeltaSeconds)
{
	if (Begun && ++Begun == 3)
	{
		Begun = 0;
		Start(*GetWorld());
	}
	if (!bRunning)
	{
		return;
	}
	// One real second is a game minute; a hitch shouldn't make it rain for an hour at once.
	const float Dm = FMath::Clamp(DeltaSeconds, 0.f, 5.f);
	const float Hold = CVarHour.GetValueOnGameThread();
	Minutes = Hold >= 0.f ? Hold * 60.f : FMath::Fmod(Minutes + Dm, 24.f * 60.f);

	const FName Forced(*CVarWeather.GetValueOnGameThread());
	if (Forced != ForcedWeather)
	{
		ForcedWeather = Forced;
		if (!Forced.IsNone())
		{
			SetWeather(Forced, true);
		}
	}
	if (ForcedWeather.IsNone() && (Left -= Dm) <= 0.f)
	{
		Advance();
	}
	Ease(Dm);
	Apply();
}

void USkyCycle::Apply()
{
	const float Hours = Minutes / 60.f;
	const FVector SunDir = BodyDirection(Hours, SunDecl);
	const float Elev = FMath::RadiansToDegrees(FMath::Asin(SunDir.Z));
	SunElevation = Elev;
	Day = Smooth(-6.f, 6.f, Elev);
	const float DuskK = FMath::Clamp(1.f - FMath::Abs(Elev + 1.f) / 7.f, 0.f, 1.f) * (1.f - Cloud * 0.75f);

	// The light: the sun, or the moon through any gaps in the cloud.
	FLinearColor SunCol(0.f, 0.f, 0.f);
	float SunW = 0.f;
	if (ADirectionalLight* L = Sun.Get())
	{
		UDirectionalLightComponent* C = CastChecked<UDirectionalLightComponent>(L->GetLightComponent());
		SunW = Smooth(-2.f, 3.f, Elev);
		float Lux;
		FVector Dir;
		if (Elev > -2.5f)
		{
			const float Low = Smooth(0.f, 12.f, Elev);
			SunCol = FMath::Lerp(FMath::Lerp(FLinearColor(1.f, 0.55f, 0.32f), FLinearColor(1.f, 0.92f, 0.82f), Low),
				FLinearColor(0.85f, 0.87f, 0.9f), Cloud * 0.8f);
			// Under thick cloud there's no sun to speak of: soft light, the shadows all but gone.
			const float Thick = Smooth(0.75f, 0.95f, Cloud);
			Lux = SunLux * SunW * FMath::Lerp(1.25f, 0.2f, Cloud) * FMath::Lerp(0.55f, 1.f, Low) * (1.f - 0.8f * Thick);
			Dir = SunDir;
		}
		else
		{
			Dir = BodyDirection(Hours, MoonDecl, 12.f);
			SunCol = FLinearColor(0.62f, 0.72f, 1.f);
			Lux = MoonLux * Smooth(-3.f, -9.f, Elev) * Smooth(0.f, 0.15f, Dir.Z) * (1.f - Cloud);
		}
		// Move the light in steps, not every frame: a moved light throws away the virtual shadow
		// map's cache, and re-rendering every page every frame cost ~2 ms. (It moves 0.23 degrees
		// a second at one game minute a second, so the default 0.25 is a step every second.)
		const float Step = CVarSunStep.GetValueOnGameThread();
		const bool bMoon = Elev <= -2.5f;
		if (Step <= 0.f || bMoon != bAppliedMoon || FVector::DotProduct(Dir, AppliedDir) < FMath::Cos(FMath::DegreesToRadians(Step)))
		{
			L->SetActorRotation((-Dir).Rotation());
			AppliedDir = Dir;
			bAppliedMoon = bMoon;
		}
		Lux *= CVarLookSun.GetValueOnGameThread();
		C->SetIntensity(Lux);
		C->SetLightColor(SunCol);
		// Source angle in whole degrees (a soft shadow's width also invalidates the cache).
		const float Angle = Elev > -2.5f ? FMath::RoundToFloat(FMath::Lerp(1.f, 13.f, Cloud)) : 1.f;
		if (Angle != AppliedAngle)
		{
			C->SetLightSourceAngle(Angle);
			AppliedAngle = Angle;
		}
		// No light (and no 0.5-1 ms of shadows) for a sun or moon too faint to see, like a moon
		// behind the overcast.
		C->SetVisibility(Lux > 0.02f);
	}

	// The sky.
	auto SkyColour = [&](int32 I)
	{
		FLinearColor Col = FMath::Lerp(FMath::Lerp(Night[I], DayCol[I], Day), Dusk[I], DuskK);
		return FMath::Lerp(Col, FMath::Lerp(GreyNight[I], GreyDay[I], Day), Cloud);
	};
	const float LookSky = CVarLookSky.GetValueOnGameThread();
	const float Deep = CVarLookBlue.GetValueOnGameThread() * Day * (1.f - Cloud);
	const FLinearColor Top = SkyColour(0) * LookSky * FMath::Lerp(FLinearColor::White, FLinearColor(0.45f, 0.62f, 0.85f), Deep);
	const FLinearColor Hor = SkyColour(1) * LookSky * FMath::Lerp(FLinearColor::White, FLinearColor(0.6f, 0.75f, 0.95f), Deep);
	if (ASkyLight* L = SkyFill.Get())
	{
		// The inverse of the clear sky's tint, brought to the same brightness: shade that's grey, not navy.
		const float Warm = CVarLookWarm.GetValueOnGameThread() * Day * (1.f - Cloud);
		L->GetLightComponent()->SetIntensity(FMath::Lerp(1.f, CVarLookFill.GetValueOnGameThread(), Day));
		L->GetLightComponent()->SetLightColor(FMath::Lerp(FLinearColor::White, FLinearColor(1.f, 0.72f, 0.48f), Warm));
	}
	if (SkyLive)
	{
		SkyLive->SetVectorParameterValue(TEXT("Zenith"), Top);
		SkyLive->SetVectorParameterValue(TEXT("Horizon"), Hor);
		SkyLive->SetVectorParameterValue(TEXT("SunDir"), FLinearColor(SunDir));
		SkyLive->SetVectorParameterValue(TEXT("SunDisc"), SunCol * (Elev > -2.5f ? SunW * 4.f : 0.f));
		SkyLive->SetScalarParameterValue(TEXT("Cloud"), Cloud);
	}

	// Haze, the colour of the horizon.
	if (AExponentialHeightFog* F = FogActor.Get())
	{
		UExponentialHeightFogComponent* C = F->GetComponent();
		C->SetFogDensity((0.02f + 0.16f * Fog * Fog) * CVarLookFog.GetValueOnGameThread());
		C->SetFogInscatteringColor(Hor * 0.3f);
	}

	// Exposure: free by day. Through twilight the bias takes up to two stops off what auto exposure
	// would make of it (else dusk looks like noon), and as it gets properly dark the limits close
	// in on the night level's exposure.
	if (APostProcessVolume* P = Exposure.Get())
	{
		static const IConsoleVariable* Ext = IConsoleManager::Get().FindConsoleVariable(
			TEXT("r.DefaultFeature.AutoExposure.ExtendDefaultLuminanceRange"));
		const bool bEV = Ext && Ext->GetInt() == 1;          // limits in EV100, else as white-point luminance
		static const FPostProcessSettings Free;
		const float Bias = Free.AutoExposureBias - 2.f * Smooth(2.f, -6.f, Elev) + CVarLookBias.GetValueOnGameThread() * Day;
		const float Contrast = FMath::Lerp(1.f, CVarLookContrast.GetValueOnGameThread(), Day);
		const float Saturation = FMath::Lerp(1.f, CVarLookSaturation.GetValueOnGameThread(), Day);
		P->Settings.bOverride_WhiteTemp = true;
		P->Settings.WhiteTemp = FMath::Lerp(6500.f, CVarLookWhite.GetValueOnGameThread(), Day * (1.f - Cloud));
		P->Settings.bOverride_ColorContrast = P->Settings.bOverride_ColorSaturation = true;
		P->Settings.ColorContrast = FVector4(1.0, 1.0, 1.0, Contrast);
		P->Settings.ColorSaturation = FVector4(1.0, 1.0, 1.0, Saturation);
		// The night level's manual exposure (-NightEV, no camera) is a histogram white point of
		// 2^(NightEV + bias), the bias being applied on top. Lerped in stops.
		const float NightLog = NightEV + Bias;
		const float N = Smooth(-2.f, -10.f, Elev);
		auto Close = [&](float Limit)
		{
			return bEV ? FMath::Lerp(Limit, NightLog, N) : FMath::Exp2(FMath::Lerp(FMath::Log2(Limit), NightLog, N));
		};
		P->Settings.AutoExposureBias = Bias;
		P->Settings.AutoExposureMinBrightness = Close(Free.AutoExposureMinBrightness);
		P->Settings.AutoExposureMaxBrightness = Close(Free.AutoExposureMaxBrightness);
	}

	// Street lamps on at sunset, earlier under heavy cloud; windows lit by who's home.
	const float LampsOn = 1.f - Smooth(-1.f, 4.f, Elev - Cloud * 3.f);
	if (GetWorld()->GetLevels().Num() != LampLevels)
	{
		GatherLamps();
		LampsApplied = -1.f;
	}
	const FVector4 Tune(CVarLampScale.GetValueOnGameThread(), CVarLampCone.GetValueOnGameThread(),
		CVarLampInner.GetValueOnGameThread(), CVarLampRadius.GetValueOnGameThread());
	if (FMath::Abs(LampsOn - LampsApplied) > 0.01f || (LampsOn != LampsApplied && (LampsOn == 0.f || LampsOn == 1.f)) || !Tune.Equals(LampTune, 0.f))
	{
		LampsApplied = LampsOn;
		LampTune = Tune;
		for (const auto& [Lamp, Full] : Lamps)
		{
			if (USpotLightComponent* C = Lamp.Get())
			{
				C->SetIntensity(Full * LampsOn * Tune.X);
				C->SetVisibility(LampsOn > 0.01f);
				if (Tune.Y > 0.f) C->SetOuterConeAngle(Tune.Y);
				if (Tune.Z > 0.f) C->SetInnerConeAngle(Tune.Z);
				if (Tune.W > 0.f) C->SetAttenuationRadius(Tune.W);
			}
		}
	}
	if (Switches)
	{
		UMaterialParameterCollectionInstance* M = GetWorld()->GetParameterCollectionInstance(Switches);
		M->SetScalarParameterValue(TEXT("Lamps"), LampsOn);
		M->SetScalarParameterValue(TEXT("Windows"), FMath::Lerp(0.2f + 0.4f * Cloud, Curve(WindowsCurve, Hours), 1.f - Day));
		M->SetScalarParameterValue(TEXT("Night"), 1.f - Day);
		M->SetScalarParameterValue(TEXT("Daylight"), Day * FMath::Lerp(1.f, 0.6f, Cloud));
		M->SetScalarParameterValue(TEXT("Shops"), Curve(ShopsCurve, Hours));
		M->SetScalarParameterValue(TEXT("Work"), Curve(WorkCurve, Hours));
	}

	if (AWeather* W = WeatherActor.Get())
	{
		W->Wetness = Wetness;
		W->Rain = Rain;
	}
}
