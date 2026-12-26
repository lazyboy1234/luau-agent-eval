--!strict
local players = game:GetService("Players")
local store = game:GetService("DataStoreService"):GetDataStore("Theme")
local connection = players.PlayerAdded:Connect(function(player)
    local ok, theme = pcall(function()
        return store:GetAsync(tostring(player.UserId))
    end)
    if ok and typeof(theme) == "string" and player.Parent == players then
        player:SetAttribute("Theme", theme)
    elseif not ok then
        warn("Could not load theme", player.UserId)
    end
end)
game:BindToClose(function() connection:Disconnect() end)
