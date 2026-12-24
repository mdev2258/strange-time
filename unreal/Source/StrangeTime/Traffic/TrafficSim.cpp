#include "TrafficSim.h"

namespace
{
constexpr float CarHalf = FTrafficSim::CarLength / 2.f;
constexpr float CmPerSecMph = 44.704f;
constexpr float PullAway = 220.f, EaseOff = 300.f, SlamOn = 900.f;    // cm/s2
constexpr float QueueGap = 200.f;                                      // bumper to bumper, stopped
constexpr float PriorityLook = 2500.f;                                // how close a car with priority counts
constexpr float SweepHalf = 95.f;                                 // half a car's width
/** How much of the road you're going into must be empty: enough to get your tail out of the junction. */
constexpr float ExitRoom = FTrafficSim::CarLength + QueueGap + CarHalf + 40.f;
/** A road shorter than this can't hold a waiting car: the junctions either side are one junction. */
constexpr float ShortRoad = ExitRoom + CarHalf;
constexpr float Patience = 10.f;                                     // seconds for oncoming before squeezing past

/** The fastest you can be going D short of having to do V. */
float FastestWithin(float D, float V = 0.f)
{
	return FMath::Sqrt(V * V + 2.f * EaseOff * FMath::Max(D, 0.f));
}
}

void FTrafficSim::Init(TSharedPtr<const FLaneData> InLanes)
{
	Lanes = InLanes;
	Cars.Reset();
	const TArray<FMapLane>& L = Lanes->Lanes;
	const int32 N = L.Num();

	// Junctions: the links that share the lane they come from or go to (union-find).
	TArray<int32> Root;
	Root.SetNumUninitialized(N);
	for (int32 i = 0; i < N; ++i)
	{
		Root[i] = i;
	}
	auto Find = [&Root](int32 i)
	{
		while (Root[i] != i)
		{
			i = Root[i] = Root[Root[i]];
		}
		return i;
	};
	TArray<int32> Into;
	Into.Init(INDEX_NONE, N);
	for (int32 i = 0; i < N; ++i)
	{
		if (L[i].Turn != ELaneTurn::None)
		{
			continue;
		}
		for (const int32 Link : L[i].Next)
		{
			Root[Find(Link)] = Find(L[i].Next[0]);
			int32& Other = Into[L[Link].Next[0]];
			if (Other != INDEX_NONE)
			{
				Root[Find(Link)] = Find(Other);
			}
			Other = Link;
		}
	}
	for (int32 i = 0; i < N; ++i)       // junctions too close to wait between are one
	{
		if (L[i].Turn == ELaneTurn::None && L[i].Length() < ShortRoad && Into[i] != INDEX_NONE)
		{
			Root[Find(Into[i])] = Find(L[i].Next[0]);
		}
	}
	JunctionOf.Init(INDEX_NONE, N);
	for (int32 i = 0; i < N; ++i)
	{
		if (L[i].Turn != ELaneTurn::None)
		{
			JunctionOf[i] = Find(i);
		}
		else if (L[i].Length() < ShortRoad)
		{
			JunctionOf[i] = Find(L[i].Next[0]);
		}
	}
	Holder.Init(0, N);

	// The two ways along a single lane are the same line, one reversed.
	TMap<TPair<FIntPoint, FIntPoint>, int32> Ends;
	auto Key = [](const FVector2f& P) { return FIntPoint(FMath::RoundToInt(P.X), FMath::RoundToInt(P.Y)); };
	Twin.Init(INDEX_NONE, N);
	for (int32 i = 0; i < N; ++i)
	{
		if (!L[i].bSingle || L[i].Turn != ELaneTurn::None)
		{
			continue;
		}
		if (const int32* Other = Ends.Find({Key(L[i].Points.Last()), Key(L[i].Points[0])}))
		{
			Twin[i] = *Other;
			Twin[*Other] = i;
		}
		Ends.Add({Key(L[i].Points[0]), Key(L[i].Points.Last())}, i);
	}

	OnLane.Reset();
	OnLane.SetNum(N);
	Bound.Init(0, N);
	Used.Reset();
}

void FTrafficSim::Index()
{
	for (const int32 Lane : Used)
	{
		OnLane[Lane].Reset();
		Bound[Lane] = 0;
	}
	Used.Reset();
	for (int32 i = 0; i < Cars.Num(); ++i)
	{
		const FTrafficState& C = Cars[i];
		OnLane[C.Lane].Add(i);
		++Bound[C.Lane];
		Used.Add(C.Lane);
		if (C.Exit != INDEX_NONE && C.Exit != C.Lane)
		{
			++Bound[C.Exit];
			Used.Add(C.Exit);
		}
	}
}

bool FTrafficSim::DeadEnd(int32 Lane) const
{
	const TArray<int32>& N = Lanes->Lanes[Lane].Next;
	return N.Num() == 1 && Lanes->Lanes[N[0]].Turn == ELaneTurn::U;
}

bool FTrafficSim::CanEnter(int32 Lane, int32 Self) const
{
	// Room for a whole car at the start of it.
	for (const int32 i : OnLane[Lane])
	{
		if (i != Self && Cars[i].S < ExitRoom)
		{
			return false;
		}
	}
	const int32 Other = Twin[Lane];
	if (Other == INDEX_NONE || Cars[Self].Lane == Other || Cars[Self].Still > Patience)
	{
		return true;          // not single, turning round at its end, or waited long enough: squeeze by
	}
	// Single: nobody coming the other way; and only one car at a time up a dead end.
	return Bound[Other] == 0 && (!DeadEnd(Lane) || Bound[Lane] == 0);
}

bool FTrafficSim::Spawn(int32 Lane, float S, int32 Kind)
{
	const FMapLane& L = Lanes->Lanes[Lane];
	if (L.Turn != ELaneTurn::None || L.Length() < 1200.f)
	{
		return false;
	}
	Index();
	if (Twin[Lane] != INDEX_NONE && (Bound[Twin[Lane]] || (DeadEnd(Lane) && Bound[Lane])))
	{
		return false;
	}
	for (const int32 i : OnLane[Lane])
	{
		if (FMath::Abs(Cars[i].S - S) < 2.f * CarLength)
		{
			return false;
		}
	}
	FTrafficState& C = Cars.AddDefaulted_GetRef();
	C.Lane = Lane;
	C.S = FMath::Clamp(S, CarHalf, L.Length() - 600.f);
	Choose(C);
	C.Kind = Kind;
	C.Speed = L.Mph * CmPerSecMph * 0.5f;
	Place(C);
	return true;
}

void FTrafficSim::Choose(FTrafficState& C)
{
	C.Then.Reset();
	C.Next = Lanes->PickNext(C.Lane, Rng);
	for (int32 Road = Lanes->Lanes[C.Next].Next[0]; JunctionOf[Road] != INDEX_NONE && C.Then.Num() < 64;)
	{
		int32 Link = Lanes->PickNext(Road, Rng);
		for (const int32 Other : Lanes->Lanes[Road].Next)      // not round and round a roundabout
		{
			if (C.Then.Contains(Lanes->Lanes[Link].Next[0]) && !C.Then.Contains(Lanes->Lanes[Other].Next[0]))
			{
				Link = Other;
			}
		}
		C.Then.Add(Road);
		C.Then.Add(Link);
		Road = Lanes->Lanes[Link].Next[0];
	}
}

void FTrafficSim::Release(FTrafficState& C)
{
	if (C.Junction != INDEX_NONE)
	{
		--Holder[C.Junction];
		C.Junction = C.Exit = INDEX_NONE;
	}
}

void FTrafficSim::Remove(int32 Index_)
{
	Release(Cars[Index_]);
	Cars.RemoveAt(Index_);      // keeps the order, so whoever draws them shuffles as little as possible
}

bool FTrafficSim::TryClaim(int32 Car, float ToEnd)
{
	FTrafficState& C = Cars[Car];
	const FMapLane& L = Lanes->Lanes[C.Lane];
	const int32 J = JunctionOf[C.Next];
	const int32 Exit = ExitOf(C);
	for (const int32 i : OnLane[C.Lane])
	{
		if (Cars[i].S > C.S)
		{
			return false;      // only the car at the front of the queue can claim it
		}
	}
	if (L.bStop && !C.bStopped)
	{
		C.bStopped = C.Speed < 10.f && ToEnd < 100.f;
		return false;
	}
	if ((L.bGiveWay || L.bStop) && ToEnd > 600.f)
	{
		return false;          // look again at the line
	}
	if ((Holder[J] && C.Junction != J) || !CanEnter(Exit, Car))
	{
		return false;
	}
	if (L.bGiveWay || L.bStop)
	{
		// Anyone with priority on their way into this junction?
		for (int32 i = 0; i < Cars.Num(); ++i)
		{
			const FTrafficState& O = Cars[i];
			const FMapLane& OL = Lanes->Lanes[O.Lane];
			if (i != Car && OL.Turn == ELaneTurn::None && !OL.bGiveWay && !OL.bStop && O.Speed > 100.f &&
				JunctionOf[O.Next] == J && OL.Length() - O.S < PriorityLook)
			{
				return false;
			}
		}
	}
	Release(C);
	C.Junction = J;
	C.Exit = Exit;
	++Holder[J];
	++Bound[Exit];
	Used.Add(Exit);
	return true;
}

void FTrafficSim::Place(FTrafficState& C) const
{
	// The middle of the car goes between where its back and front are, so it swings through corners.
	const FMapLane& L = Lanes->Lanes[C.Lane];
	const float Front = C.S + CarHalf * 0.6f;
	const FVector2f F = Front <= L.Length() ? L.PointAt(Front) : Lanes->Lanes[C.Next].PointAt(Front - L.Length());
	FVector2f BackDir;
	const FVector2f B = L.PointAt(C.S - CarHalf * 0.6f, &BackDir);
	C.Dir = FVector2f::DistSquared(F, B) > 1.f ? (F - B).GetSafeNormal() : BackDir;
	C.Pos = L.PointAt(C.S) + FVector2f(C.Dir.Y, -C.Dir.X) * C.Shift;
}

void FTrafficSim::Step(float Dt, TConstArrayView<FVector3f> People, TConstArrayView<FVector3f> Standing)
{
	Index();
	const TArray<FMapLane>& All = Lanes->Lanes;
	for (int32 i = 0; i < Cars.Num(); ++i)
	{
		FTrafficState& C = Cars[i];
		const FMapLane& L = All[C.Lane];
		const float Len = L.Length();
		TArray<int32, TInlineAllocator<8>> Path;       // where it goes after this lane
		Path.Add(C.Next);
		Path.Append(C.Then);
		if (All[Path.Last()].Turn != ELaneTurn::None)
		{
			Path.Add(All[Path.Last()].Next[0]);
		}

		auto Limit = [](const FMapLane& A)
		{
			const float V = A.Mph * CmPerSecMph;
			return A.Turn == ELaneTurn::U ? 200.f : A.Turn == ELaneTurn::Left || A.Turn == ELaneTurn::Right ? 400.f
				: A.bRoundabout ? FMath::Min(V, 600.f) : V;
		};
		float Target = Limit(L);
		Target = FMath::Min(Target, FastestWithin(Len - C.S, Limit(All[C.Next])));

		// The junction at the end of a road is a wall until it's yours.
		if (JunctionOf[C.Lane] == INDEX_NONE)
		{
			const float ToEnd = Len - CarHalf - C.S;
			const bool bMine = C.Junction == JunctionOf[C.Next] && C.Exit == ExitOf(C);
			if (!bMine && (ToEnd > C.Speed * C.Speed / (2.f * EaseOff) + 800.f || !TryClaim(i, ToEnd)))
			{
				Target = FMath::Min(Target, FastestWithin(ToEnd));
			}
		}

		// The car in front: along this lane, then the ones it'll take next.
		{
			float Ahead = TNumericLimits<float>::Max();
			for (const int32 k : OnLane[C.Lane])
			{
				if (k != i && Cars[k].S > C.S)
				{
					Ahead = FMath::Min(Ahead, Cars[k].S - C.S);
				}
			}
			float Base = Len - C.S;
			for (const int32 Lane : Path)
			{
				if (Ahead < TNumericLimits<float>::Max() || Base > 3000.f)
				{
					break;
				}
				for (const int32 k : OnLane[Lane])
				{
					if (k != i)
					{
						Ahead = FMath::Min(Ahead, Base + Cars[k].S);
					}
				}
				Base += All[Lane].Length();
			}
			if (Ahead < TNumericLimits<float>::Max())
			{
				Target = FMath::Min(Target, FastestWithin(Ahead - CarLength - QueueGap));
			}
		}

		// Anyone or anything in the road: walk the path ahead a metre and a half at a time.
		bool bPerson = false, bBlocked = false;
		if (People.Num() || Standing.Num())
		{
			const float Look = C.Speed * C.Speed / (2.f * EaseOff) + 900.f;
			const FVector2f Here = L.PointAt(C.S);
			TArray<FVector3f, TInlineAllocator<16>> Near;
			auto Gather = [&](TConstArrayView<FVector3f> From)
			{
				for (const FVector3f& P : From)
				{
					if (FVector2f::DistSquared(Here, FVector2f(P.X, P.Y)) < FMath::Square(Look + CarHalf + P.Z))
					{
						Near.Add(P);
					}
				}
			};
			Gather(People);
			const int32 Folk = Near.Num();      // people first: the rest of Near is things
			Gather(Standing);
			for (float D = CarHalf; Near.Num() && D < CarHalf + Look && !bBlocked; D += 150.f)
			{
				float At = C.S + D;
				int32 Lane = C.Lane;
				for (int32 k = 0; k < Path.Num() && At > All[Lane].Length(); ++k)
				{
					At -= All[Lane].Length();
					Lane = Path[k];
				}
				const FVector2f Q = All[Lane].PointAt(At);
				for (int32 n = 0; n < Near.Num(); ++n)
				{
					if (FVector2f::DistSquared(Q, FVector2f(Near[n].X, Near[n].Y)) < FMath::Square(SweepHalf + Near[n].Z))
					{
						Target = FMath::Min(Target, FastestWithin(D - CarHalf - 150.f));
						bPerson = n < Folk;
						bBlocked = true;
						break;
					}
				}
			}
		}

		// Meeting someone on a single lane: both pull over and creep by.
		float Over = 0.f;
		if (Twin[C.Lane] != INDEX_NONE)
		{
			for (const int32 k : OnLane[Twin[C.Lane]])
			{
				if (FVector2f::DistSquared(Cars[k].Pos, C.Pos) < FMath::Square(1500.f))
				{
					Over = 95.f;
					Target = FMath::Min(Target, 300.f);
				}
			}
		}
		C.Shift = FMath::FInterpConstantTo(C.Shift, Over, Dt, 120.f);

		C.Speed = Target < C.Speed ? FMath::Max(Target, C.Speed - SlamOn * Dt) : FMath::Min(Target, C.Speed + PullAway * Dt);
		C.Still = C.Speed < 20.f && !bPerson ? C.Still + Dt : 0.f;
		C.S += C.Speed * Dt;

		// Waiting a long time for a road that stays busy: try another way.
		if (JunctionOf[C.Lane] == INDEX_NONE && C.Junction == INDEX_NONE && C.Still > 6.f && FMath::Fmod(C.Still, 6.f) < Dt)
		{
			Choose(C);
		}

		if (C.S > Len)
		{
			if (JunctionOf[C.Lane] == INDEX_NONE && !(C.Junction == JunctionOf[C.Next] && C.Exit == ExitOf(C)))
			{
				C.S = Len;          // never into a junction that isn't yours
				C.Speed = 0.f;
			}
			else
			{
				C.S -= Len;
				C.Lane = C.Next;
				C.bStopped = false;
				if (C.Then.Num())
				{
					C.Next = C.Then[0];
					C.Then.RemoveAt(0);
				}
				else if (All[C.Lane].Turn != ELaneTurn::None)
				{
					C.Next = All[C.Lane].Next[0];
				}
				else
				{
					Choose(C);
				}
			}
		}
		// Out the far side: somebody else's turn.
		if (C.Lane == C.Exit && C.S > CarHalf)
		{
			Release(C);
		}
		Place(C);
	}
}
