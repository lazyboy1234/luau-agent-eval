--!strict
local players = game:GetService("Players")
local store = game:GetService("DataStoreService"):GetDataStore("Theme")
local connection = players.PlayerAdded:Connect(function()
    local player = players.LocalPlayer
    player:SetAttribute("Theme", store:GetAsync(tostring(player.UserId)))
end)
game:BindToClose(function() connection:Disconnect() end)
