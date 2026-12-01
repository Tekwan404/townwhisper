package widgets.Gameplay.SimInfoHUD.SimInfoTray
{
    import flash.geom.Point;
    import gamedata.Gameplay.InteractionMenu.InteractionCategory;

    public interface IPhoneScreen
    {
        function SetData(categories:Array, tools:Array, index:int, transition:Boolean = false):InteractionCategory;
        function RefreshUIForCategories(categories:Array):void;
        function RetrieveCategoryPosition(index:int):Point;
        function OnScreenSwitchComplete(index:int):void;
        function TryRemoveScreenFocus():void;
    }
}
