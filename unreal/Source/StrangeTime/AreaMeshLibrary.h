#pragma once

#include "Kismet/BlueprintFunctionLibrary.h"
#include "AreaMeshLibrary.generated.h"

class AActor;
class UStaticMesh;

/** Editor only: turns an area's meshes (tools/ue/build_area.py) into Nanite static meshes. */
UCLASS()
class STRANGETIME_API UAreaMeshLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	/**
	 * Reads JsonPath and makes one static mesh per cell in PackageFolder (e.g. /Game/Area/walmer_road),
	 * each section using the material <MaterialFolder>/M_<mat>. The meshes aren't saved: the caller
	 * saves them. Does nothing outside the editor.
	 */
	UFUNCTION(BlueprintCallable, Category = "StrangeTime|Area")
	static TArray<UStaticMesh*> BuildAreaMeshes(const FString& JsonPath, const FString& PackageFolder,
		const FString& MaterialFolder);

	/**
	 * Adds the kit parts listed in JsonPath's "instances" ({"part", "t": [x, y, z, yaw, scale x]})
	 * to Owner, one instanced mesh component per part, using <MeshFolder>/Kit_<part>.
	 * Returns how many instances were added.
	 */
	UFUNCTION(BlueprintCallable, Category = "StrangeTime|Area")
	static int32 AddKitInstances(AActor* Owner, const FString& JsonPath, const FString& MeshFolder);
};
