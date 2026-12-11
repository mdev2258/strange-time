#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "MapUI.generated.h"

class UMinimap;

/**
 * A quick look at the map UI without a HUD: st.Minimap 1 puts the radar bottom left, 0 takes it
 * away. The game's HUD (the Player agent's) creates its own UMinimap and leaves this at 0.
 */
UCLASS()
class STRANGETIME_API UMapUI : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	virtual bool DoesSupportWorldType(const EWorldType::Type WorldType) const override;
	virtual void Tick(float DeltaSeconds) override;
	virtual TStatId GetStatId() const override;

private:
	UPROPERTY(Transient)
	TObjectPtr<UMinimap> Minimap;
};
