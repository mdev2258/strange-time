#include "MapData.h"

#include "Dom/JsonObject.h"
#include "Algo/Reverse.h"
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
	return MapName.Contains(TEXT("Fratton")) ? TEXT("fratton_southsea") : MapName.Contains(TEXT("Seafront")) ? TEXT("southsea_seafront")
		: MapName.Contains(TEXT("AlbertRoad")) ? TEXT("albert_road") : TEXT("walmer_road");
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
				D->Bounds += Box;
				B.Centre = Box.GetCenter();
				for (const FVector2f& P : B.Ring)
				{
					B.Radius = FMath::Max(B.Radius, FVector2f::Distance(P, B.Centre));
				}
			}
		}
		for (const FMapRoad& R : D->Roads)
		{
			for (const FVector2f& P : R.Points)
			{
				D->Bounds += P;
			}
		}
		const TArray<TSharedPtr<FJsonValue>>* Pois = nullptr;
		if (Root->TryGetArrayField(TEXT("pois"), Pois))
		{
			for (const TSharedPtr<FJsonValue>& V : *Pois)
			{
				const TSharedPtr<FJsonObject> O = V->AsObject();
				const TArray<TSharedPtr<FJsonValue>>* Pos = nullptr;
				if (O && O->TryGetArrayField(TEXT("pos"), Pos) && Pos->Num() >= 2)
				{
					FMapPoi& P = D->Pois.AddDefaulted_GetRef();
					P.Name = O->GetStringField(TEXT("name"));
					P.Kind = O->GetStringField(TEXT("kind"));
					P.At = FVector2f((*Pos)[0]->AsNumber(), (*Pos)[1]->AsNumber());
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


// ---------------------------------------------------------------- the road graph

// Roads meet where they share a point exactly (the exporter cuts them there), so every distinct
// road point is a node and every stretch between two is an arc: one-way ones one way only.
struct FMapData::FGraph
{
	struct FArc { int32 To; float Len; };
	struct FSeg { int32 A, B; bool bFwd, bBack; };   // A to B along the road; which ways you may go
	TArray<FVector2f> Pos;
	TArray<TArray<FArc>> Out;
	TArray<FSeg> Segs;
};

const FMapData::FGraph& FMapData::GetGraph() const
{
	if (!Graph.IsValid())
	{
		Graph = MakeShared<FGraph>();
		FGraph& G = *Graph;
		TMap<FIntPoint, int32> Ids;
		auto Node = [&](const FVector2f& P) -> int32
		{
			const FIntPoint K(FMath::RoundToInt(P.X), FMath::RoundToInt(P.Y));
			if (const int32* Found = Ids.Find(K))
			{
				return *Found;
			}
			Ids.Add(K, G.Pos.Num());
			G.Out.AddDefaulted();
			return G.Pos.Add(P);
		};
		for (const FMapRoad& R : Roads)
		{
			for (int32 i = 0; i + 1 < R.Points.Num(); ++i)
			{
				const int32 A = Node(R.Points[i]);
				const int32 B = Node(R.Points[i + 1]);
				if (A == B)
				{
					continue;
				}
				const bool bFwd = R.OneWay >= 0;
				const bool bBack = R.OneWay <= 0;
				const float Len = FVector2f::Distance(G.Pos[A], G.Pos[B]);
				if (bFwd)
				{
					G.Out[A].Add({B, Len});
				}
				if (bBack)
				{
					G.Out[B].Add({A, Len});
				}
				G.Segs.Add({A, B, bFwd, bBack});
			}
		}
	}
	return *Graph;
}

namespace
{
struct FSnap
{
	int32 Seg = INDEX_NONE;
	FVector2f Q = FVector2f::ZeroVector;   // the point on the road
	float T = 0.f;                         // how far along the segment, 0 (A) to 1 (B)
};
}

template <typename TGraph>
static FSnap SnapToRoad(const TGraph& G, const FVector2f& P)
{
	FSnap Best;
	float BestD = TNumericLimits<float>::Max();
	for (int32 i = 0; i < G.Segs.Num(); ++i)
	{
		const FVector2f A = G.Pos[G.Segs[i].A];
		const FVector2f D = G.Pos[G.Segs[i].B] - A;
		const float L2 = D.SizeSquared();
		const float T = L2 > 0.f ? FMath::Clamp(FVector2f::DotProduct(P - A, D) / L2, 0.f, 1.f) : 0.f;
		const FVector2f Q = A + D * T;
		const float Dist = FVector2f::DistSquared(P, Q);
		if (Dist < BestD)
		{
			BestD = Dist;
			Best = {i, Q, T};
		}
	}
	return Best;
}

FVector2f FMapData::NearestOnRoad(const FVector2f& P) const
{
	const FSnap S = SnapToRoad(GetGraph(), P);
	return S.Seg == INDEX_NONE ? P : S.Q;
}

TArray<FVector2f> FMapData::Route(const FVector2f& From, const FVector2f& To, bool bOneWays) const
{
	const FGraph& G = GetGraph();
	const FSnap F = SnapToRoad(G, From);
	const FSnap T = SnapToRoad(G, To);
	if (F.Seg == INDEX_NONE || T.Seg == INDEX_NONE)
	{
		return {};
	}
	const FGraph::FSeg& SF = G.Segs[F.Seg];
	const FGraph::FSeg& ST = G.Segs[T.Seg];
	auto Fwd = [&](const FGraph::FSeg& S) { return S.bFwd || !bOneWays; };
	auto Back = [&](const FGraph::FSeg& S) { return S.bBack || !bOneWays; };

	// Two extra nodes: you (Start) and where you're going (Goal), sitting on their stretch of road.
	const int32 N = G.Pos.Num();
	const int32 Start = N;
	const int32 Goal = N + 1;
	auto PosOf = [&](int32 Id) { return Id == Start ? F.Q : Id == Goal ? T.Q : G.Pos[Id]; };
	auto Expand = [&](int32 U, auto&& Fn)
	{
		if (U == Start)
		{
			if (Fwd(SF)) { Fn(SF.B, FVector2f::Distance(F.Q, G.Pos[SF.B])); }
			if (Back(SF)) { Fn(SF.A, FVector2f::Distance(F.Q, G.Pos[SF.A])); }
			if (F.Seg == T.Seg && (T.T >= F.T ? Fwd(SF) : Back(SF)))
			{
				Fn(Goal, FVector2f::Distance(F.Q, T.Q));   // same stretch: straight there
			}
			return;
		}
		for (const FGraph::FArc& Arc : G.Out[U])
		{
			Fn(Arc.To, Arc.Len);
		}
		if (U == ST.A && Fwd(ST)) { Fn(Goal, FVector2f::Distance(G.Pos[U], T.Q)); }
		if (U == ST.B && Back(ST)) { Fn(Goal, FVector2f::Distance(G.Pos[U], T.Q)); }
	};

	struct FOpen
	{
		float F;
		int32 Id;
		bool operator<(const FOpen& O) const { return F < O.F; }
	};
	TArray<float> Cost;
	Cost.Init(TNumericLimits<float>::Max(), N + 2);
	TArray<int32> Came;
	Came.Init(INDEX_NONE, N + 2);
	TArray<bool> Done;
	Done.Init(false, N + 2);
	TArray<FOpen> Open;
	Cost[Start] = 0.f;
	Open.HeapPush({FVector2f::Distance(F.Q, T.Q), Start});
	while (Open.Num())
	{
		FOpen Cur;
		Open.HeapPop(Cur);
		if (Done[Cur.Id])
		{
			continue;
		}
		Done[Cur.Id] = true;
		if (Cur.Id == Goal)
		{
			break;
		}
		Expand(Cur.Id, [&](int32 V, float Len)
		{
			const float C = Cost[Cur.Id] + Len;
			if (!Done[V] && C < Cost[V])
			{
				Cost[V] = C;
				Came[V] = Cur.Id;
				Open.HeapPush({C + FVector2f::Distance(PosOf(V), T.Q), V});
			}
		});
	}
	if (!Done[Goal])
	{
		return {};
	}
	TArray<FVector2f> Path;
	for (int32 Id = Goal; Id != INDEX_NONE; Id = Came[Id])
	{
		Path.Add(PosOf(Id));
	}
	Algo::Reverse(Path);
	return Path;
}

bool FMapData::RandomRoadSpot(const FVector2f& Centre, float Min, float Max, FRandomStream& Rng, FVector2f& Out) const
{
	// Every road point in the ring, then one of them at random: picking a random road and hoping it
	// passes within 50 m of you missed more often than not on a big area. A miss widens the ring.
	const FGraph& G = GetGraph();
	for (int32 Pass = 0; Pass < 3; ++Pass)
	{
		const float Lo = Pass == 2 ? Min * 0.5f : Min;
		const float Hi = Pass == 0 ? Max : Max * (Pass == 1 ? 1.6f : 2.5f);
		TArray<FVector2f> Found;
		for (const FGraph::FSeg& S : G.Segs)
		{
			const FVector2f A = G.Pos[S.A];
			const FVector2f D = G.Pos[S.B] - A;
			const float L2 = D.SizeSquared();
			const float Near = L2 > 0.f ? FMath::Clamp(FVector2f::DotProduct(Centre - A, D) / L2, 0.f, 1.f) : 0.f;
			if (FVector2f::Distance(A + D * Near, Centre) > Hi)
			{
				continue;
			}
			const int32 Steps = FMath::Max(1, FMath::CeilToInt(FMath::Sqrt(L2) / 400.f));    // a point every 4 m
			for (int32 i = 0; i <= Steps; ++i)
			{
				const FVector2f P = A + D * (float(i) / Steps);
				const float Dist = FVector2f::Distance(P, Centre);
				if (Dist >= Lo && Dist <= Hi)
				{
					Found.Add(P);
				}
			}
		}
		if (Found.Num())
		{
			Out = Found[Rng.RandRange(0, Found.Num() - 1)];
			return true;
		}
	}
	return false;
}
