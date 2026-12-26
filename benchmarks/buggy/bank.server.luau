--!strict
local coins = game:GetService("DataStoreService"):GetDataStore("Coins")
game:GetService("Players").PlayerRemoving:Connect(function(player)
    local ok, err = pcall(function()
        local key = tostring(player.UserId)
        local old = coins:GetAsync(key) or 0
        coins:SetAsync(key, old + (player:GetAttribute("UnbankedCoins") or 0))
    end)
    if not ok then warn(err) end
end)
