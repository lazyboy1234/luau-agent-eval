--!strict
local claim = game:GetService("ReplicatedStorage"):WaitForChild("Claim") :: RemoteEvent
claim.OnServerEvent:Connect(function(player, amount)
    player:SetAttribute("Coins", (player:GetAttribute("Coins") or 0) + amount)
end)
