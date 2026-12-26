--!strict
local players = game:GetService("Players")
local claim = game:GetService("ReplicatedStorage"):WaitForChild("Claim") :: RemoteEvent
local nextClaim: {[Player]: number} = {}

local connection = claim.OnServerEvent:Connect(function(player, code: unknown)
    local now = os.clock()
    if now < (nextClaim[player] or 0) then return end
    nextClaim[player] = now + 1
    if typeof(code) ~= "string" or code ~= "daily" then return end
    if player:GetAttribute("DailyReady") ~= true then return end
    player:SetAttribute("DailyReady", false)
    player:SetAttribute("Coins", (player:GetAttribute("Coins") or 0) + 10)
end)

players.PlayerRemoving:Connect(function(player)
    nextClaim[player] = nil
end)
script.Destroying:Once(function()
    connection:Disconnect()
    table.clear(nextClaim)
end)
