#include "LaneData.h"

#include "Misc/AutomationTest.h"

#if WITH_DEV_AUTOMATION_TESTS

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FLaneDataTest, "StrangeTime.Traffic.Lanes", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FLaneDataTest::RunTest(const FString&)
{
	const TSharedPtr<const FLaneData> D = FLaneData::Get(TEXT("fratton_southsea"));
	if (!TestTrue(TEXT("Fratton's lanes load"), D.IsValid() && D->Lanes.Num() > 3000))
	{
		return false;
	}
	int32 Broken = 0, Lost = 0, GiveWays = 0;
	for (int32 i = 0; i < D->Lanes.Num(); ++i)
	{
		const FMapLane& L = D->Lanes[i];
		GiveWays += L.bGiveWay;
		Broken += L.Points.Num() < 2 || !L.Next.Num();
		for (const int32 N : L.Next)
		{
			Broken += !D->Lanes.IsValidIndex(N) || FVector2f::Distance(L.Points.Last(), D->Lanes[N].Points[0]) > 2.f;
		}
		// Ask for the lane you're half way along, heading its way: it should be that one (or one on top of it).
		FVector2f Dir;
		const FVector2f Mid = L.PointAt(L.Length() / 2.f, &Dir);
		float S = 0.f;
		const int32 Found = D->Nearest(Mid, Dir, S);
		Lost += Found == INDEX_NONE || FVector2f::Distance(D->Lanes[Found].PointAt(S), Mid) > 2.f;
	}
	TestEqual(TEXT("Every lane leads into another that starts where it ends"), Broken, 0);
	TestEqual(TEXT("Nearest finds the lane you're on"), Lost, 0);
	TestTrue(TEXT("Some lanes give way"), GiveWays > 100);
	float S = 0.f;
	TestEqual(TEXT("Nothing near the middle of nowhere"), D->Nearest(FVector2f(1e7f, 0.f), FVector2f::ZeroVector, S), int32(INDEX_NONE));
	return true;
}

#endif
