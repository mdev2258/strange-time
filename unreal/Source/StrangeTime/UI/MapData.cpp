#include "MapData.h"

#include "Dom/JsonObject.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

DEFINE_LOG_CATEGORY_STATIC(LogMapData, Log, All);

namespace
{
void ReadPoints(const TArray<TSharedPtr<FJsonValue>>& In, TArray<FVector2f>& Out)
{
	for (const TSharedPtr<FJsonValue>& V : In)
	{
		const TArray<TSharedPtr<FJsonValue>>& P = V->AsArray();
		if (P.Num() >= 2)
		{
			Out.Emplace(P[0]->AsNumber(), P[1]->AsNumber());
		}
	}
}
}

FString FMapData::AreaForMap(const FString& MapName)
{
	return MapName.Contains(TEXT("Fratton")) ? TEXT("fratton_southsea") : TEXT("walmer_road");
}

TSharedPtr<const FMapData> FMapData::Get(const FString& Area)
{
	static TMap<FString, TSharedPtr<const FMapData>> Cache;
	if (const TSharedPtr<const FMapData>* Found = Cache.Find(Area))
	{
		return *Found;
	}

	TSharedPtr<const FMapData> Result;
	FString Text;
	TSharedPtr<FJsonObject> Root;
	if (FFileHelper::LoadFileToString(Text, *(FPaths::ProjectDir() / TEXT("Data") / Area + TEXT(".json"))) &&
		FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) && Root.IsValid())
	{
		TSharedRef<FMapData> D = MakeShared<FMapData>();
		D->Area = Area;
		const TArray<TSharedPtr<FJsonValue>>* Roads = nullptr;
		if (Root->TryGetArrayField(TEXT("roads"), Roads))
		{
			for (const TSharedPtr<FJsonValue>& V : *Roads)
			{
				const TSharedPtr<FJsonObject> O = V->AsObject();
				const TArray<TSharedPtr<FJsonValue>>* Pts = nullptr;
				if (!O || !O->TryGetArrayField(TEXT("points"), Pts))
				{
					continue;
				}
				FMapRoad& R = D->Roads.AddDefaulted_GetRef();
				R.Name = O->GetStringField(TEXT("name"));
				R.Type = O->GetStringField(TEXT("type"));
				R.WidthCm = O->GetNumberField(TEXT("width_cm"));
				R.OneWay = O->HasField(TEXT("oneway")) ? int32(O->GetNumberField(TEXT("oneway"))) : 0;
				R.Mph = O->HasField(TEXT("mph")) ? int32(O->GetNumberField(TEXT("mph"))) : 0;
				ReadPoints(*Pts, R.Points);
			}
		}
		const TArray<TSharedPtr<FJsonValue>>* Buildings = nullptr;
		if (Root->TryGetArrayField(TEXT("buildings"), Buildings))
		{
			for (const TSharedPtr<FJsonValue>& V : *Buildings)
			{
				const TSharedPtr<FJsonObject> O = V->AsObject();
				const TArray<TSharedPtr<FJsonValue>>* Ring = nullptr;
				if (!O || !O->TryGetArrayField(TEXT("ring"), Ring))
				{
					continue;
				}
				FMapBuilding& B = D->Buildings.AddDefaulted_GetRef();
				ReadPoints(*Ring, B.Ring);
				FBox2f Box(ForceInit);
				for (const FVector2f& P : B.Ring)
				{
					Box += P;
				}
				B.Centre = Box.GetCenter();
				for (const FVector2f& P : B.Ring)
				{
					B.Radius = FMath::Max(B.Radius, FVector2f::Distance(P, B.Centre));
				}
			}
		}
		UE_LOG(LogMapData, Log, TEXT("%s: %d roads, %d buildings"), *Area, D->Roads.Num(), D->Buildings.Num());
		Result = D;
	}
	else
	{
		UE_LOG(LogMapData, Warning, TEXT("No map data for '%s' (Data/%s.json)"), *Area, *Area);
	}
	Cache.Add(Area, Result);
	return Result;
}

bool FMapData::RandomRoadSpot(const FVector2f& Centre, float Min, float Max, FRandomStream& Rng, FVector2f& Out) const
{
	for (int32 Try = 0; Try < 400 && Roads.Num(); ++Try)
	{
		const FMapRoad& R = Roads[Rng.RandRange(0, Roads.Num() - 1)];
		if (R.Points.Num() < 2)
		{
			continue;
		}
		const int32 i = Rng.RandRange(0, R.Points.Num() - 2);
		const FVector2f P = FMath::Lerp(R.Points[i], R.Points[i + 1], Rng.FRand());
		const float D = FVector2f::Distance(P, Centre);
		if (D >= Min && D <= Max)
		{
			Out = P;
			return true;
		}
	}
	return false;
}
