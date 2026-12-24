#include "TrafficSim.h"

#include "Misc/AutomationTest.h"

#if WITH_DEV_AUTOMATION_TESTS

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FTrafficSimTest, "StrangeTime.Traffic.Sim", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FTrafficSimTest::RunTest(const FString&)
{
	const TSharedPtr<const FLaneData> Lanes = FLaneData::Get(TEXT("fratton_southsea"));
	if (!TestTrue(TEXT("Lanes"), Lanes.IsValid()))
	{
		return false;
	}

	// Somebody stood in the road: the car stops short of them.
	FTrafficSim One;
	One.Init(Lanes);
	const int32 Long = Lanes->Lanes.IndexOfByPredicate([](const FMapLane& L) { return L.Turn == ELaneTurn::None && L.Length() > 6000.f && L.Points.Num() == 2; });
	if (!TestTrue(TEXT("A long straight lane"), Long != INDEX_NONE && One.Spawn(Long, 500.f, 0)))
	{
		return false;
	}
	const FVector2f Person = Lanes->Lanes[Long].PointAt(4000.f);
	const FVector3f People[] = {FVector3f(Person.X, Person.Y, 40.f)};
	for (int32 i = 0; i < 600; ++i)
	{
		One.Step(1.f / 30.f, People);
	}
	const float Gap = FVector2f::Distance(One.Cars[0].Pos, Person) - FTrafficSim::CarLength / 2.f;
	TestTrue(FString::Printf(TEXT("Stops for a person (%.0f cm short, %.0f cm/s)"), Gap, One.Cars[0].Speed), Gap > 30.f && Gap < 600.f && One.Cars[0].Speed < 1.f);
	TestEqual(TEXT("And waits for them for ever"), One.Cars[0].Still, 0.f);

	// The same spot, but it's a car somebody left there: stop short of it too, and count it as stuck.
	for (int32 i = 0; i < 900; ++i)
	{
		One.Step(1.f / 30.f, {}, People);
	}
	TestTrue(TEXT("Doesn't drive through a car left in the road"), One.Cars[0].Speed < 1.f && FVector2f::Distance(One.Cars[0].Pos, Person) - FTrafficSim::CarLength / 2.f > 30.f);
	TestTrue(FString::Printf(TEXT("Gives up on it (still %.0f s)"), One.Cars[0].Still), One.Cars[0].Still > 20.f);

	// Five minutes of a busy Fratton: nobody drives through anybody, and it keeps moving.
	FTrafficSim Sim;
	Sim.Init(Lanes);
	FRandomStream Rng(7);
	for (int32 Tries = 0; Tries < 20000 && Sim.Cars.Num() < 600; ++Tries)
	{
		const int32 L = Rng.RandRange(0, Lanes->Lanes.Num() - 1);
		Sim.Spawn(L, Rng.FRand() * Lanes->Lanes[L].Length(), 0);
	}
	TestEqual(TEXT("600 cars find room"), Sim.Cars.Num(), 600);
	const float Dt = 1.f / 30.f;
	int32 Touching = 0, Samples = 0;
	double Moving = 0.0;
	for (int32 Frame = 0; Frame < 9000; ++Frame)
	{
		Sim.Step(Dt, {});
		if (Frame % 30 == 0)
		{
			for (int32 i = 0; i < Sim.Cars.Num(); ++i)
			{
				Moving += Sim.Cars[i].Speed > 100.f;
				++Samples;
				for (int32 k = i + 1; k < Sim.Cars.Num(); ++k)
				{
					Touching += FVector2f::DistSquared(Sim.Cars[i].Pos, Sim.Cars[k].Pos) < FMath::Square(150.f);
				}
			}
		}
	}
	int32 Jammed = 0;
	for (const FTrafficState& C : Sim.Cars)
	{
		Jammed += C.Still > 30.f;
	}
	const double Share = Moving / FMath::Max(Samples, 1);
	AddInfo(FString::Printf(TEXT("moving %.0f%%, jammed at the end %d of %d, touching %d car-seconds of %d"), 100.0 * Share, Jammed, Sim.Cars.Num(), Touching, Samples));
	TestTrue(TEXT("Most keep moving"), Share > 0.7);
	TestTrue(TEXT("Few jam"), Jammed < 30);
	TestTrue(TEXT("Hardly ever two in one place"), Touching * 1000 < Samples);
	return true;
}

#endif
