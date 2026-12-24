#include "LaneData.h"

#include "Algo/BinarySearch.h"
#include "Dom/JsonObject.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

DEFINE_LOG_CATEGORY_STATIC(LogLaneData, Log, All);

FVector2f FMapLane::PointAt(float S, FVector2f* OutDir) const
{
	// The segment S falls in: the first point beyond it, and the one before.
	const int32 i = FMath::Clamp(Algo::UpperBound(Along, S), 1, Points.Num() - 1);
	const float Span = Along[i] - Along[i - 1];
	if (OutDir)
	{
		*OutDir = (Points[i] - Points[i - 1]).GetSafeNormal();
	}
	return FMath::Lerp(Points[i - 1], Points[i], Span > 0.f ? FMath::Clamp((S - Along[i - 1]) / Span, 0.f, 1.f) : 0.f);
}

TSharedPtr<const FLaneData> FLaneData::Get(const FString& Area)
{
	static TMap<FString, TSharedPtr<const FLaneData>> Cache;
	if (const TSharedPtr<const FLaneData>* Found = Cache.Find(Area))
	{
		return *Found;
	}

	TSharedPtr<const FLaneData> Result;
	FString Text;
	TSharedPtr<FJsonObject> Root;
	const TArray<TSharedPtr<FJsonValue>>* In = nullptr;
	if (FFileHelper::LoadFileToString(Text, *(FPaths::ProjectDir() / TEXT("Data") / Area + TEXT(".lanes.json"))) &&
		FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) && Root.IsValid() &&
		Root->TryGetArrayField(TEXT("lanes"), In))
	{
		TSharedRef<FLaneData> D = MakeShared<FLaneData>();
		D->Lanes.Reserve(In->Num());
		for (const TSharedPtr<FJsonValue>& V : *In)
		{
			const TSharedPtr<FJsonObject> O = V->AsObject();
			FMapLane& L = D->Lanes.AddDefaulted_GetRef();
			for (const TSharedPtr<FJsonValue>& P : O->GetArrayField(TEXT("points")))
			{
				const FVector2f At(P->AsArray()[0]->AsNumber(), P->AsArray()[1]->AsNumber());
				L.Along.Add(L.Points.Num() ? L.Along.Last() + FVector2f::Distance(L.Points.Last(), At) : 0.f);
				L.Points.Add(At);
			}
			for (const TSharedPtr<FJsonValue>& N : O->GetArrayField(TEXT("next")))
			{
				L.Next.Add(int32(N->AsNumber()));
			}
			L.Mph = O->GetNumberField(TEXT("mph"));
			L.RoomCm = O->GetNumberField(TEXT("room_cm"));
			FString Turn;
			if (O->TryGetStringField(TEXT("turn"), Turn))
			{
				L.Turn = Turn == TEXT("left") ? ELaneTurn::Left : Turn == TEXT("right") ? ELaneTurn::Right
					: Turn == TEXT("u") ? ELaneTurn::U : ELaneTurn::Straight;
			}
			O->TryGetBoolField(TEXT("give_way"), L.bGiveWay);
			O->TryGetBoolField(TEXT("stop"), L.bStop);
			O->TryGetBoolField(TEXT("roundabout"), L.bRoundabout);
			O->TryGetBoolField(TEXT("single"), L.bSingle);
		}
		UE_LOG(LogLaneData, Log, TEXT("%s: %d lanes"), *Area, D->Lanes.Num());
		Result = D;
	}
	else
	{
		UE_LOG(LogLaneData, Warning, TEXT("No lanes for '%s' (Data/%s.lanes.json)"), *Area, *Area);
	}
	Cache.Add(Area, Result);
	return Result;
}

int32 FLaneData::Nearest(const FVector2f& P, const FVector2f& Heading, float& OutS, float MaxDist) const
{
	// ponytail: every segment (35k on Fratton), fine for now and then; a grid if it's ever per car per frame.
	int32 Best = INDEX_NONE;
	float BestD = FMath::Square(MaxDist);
	for (int32 l = 0; l < Lanes.Num(); ++l)
	{
		const FMapLane& L = Lanes[l];
		for (int32 i = 1; i < L.Points.Num(); ++i)
		{
			const FVector2f A = L.Points[i - 1];
			const FVector2f D = L.Points[i] - A;
			if (FVector2f::DotProduct(D, Heading) < 0.f)
			{
				continue;
			}
			const float T = FMath::Clamp(FVector2f::DotProduct(P - A, D) / FMath::Max(D.SizeSquared(), 1.f), 0.f, 1.f);
			const float Dist = FVector2f::DistSquared(P, A + D * T);
			if (Dist < BestD)
			{
				BestD = Dist;
				Best = l;
				OutS = FMath::Lerp(L.Along[i - 1], L.Along[i], T);
			}
		}
	}
	return Best;
}
