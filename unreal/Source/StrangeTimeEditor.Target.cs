using UnrealBuildTool;

public class StrangeTimeEditorTarget : TargetRules
{
	public StrangeTimeEditorTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Editor;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("StrangeTime");
	}
}
