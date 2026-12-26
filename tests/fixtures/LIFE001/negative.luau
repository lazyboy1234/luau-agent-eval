--!strict
return function(player: Player)
    local handle = game:GetService("RunService").Heartbeat:Connect(function()
        print(player.Name)
    end)
    player.Destroying:Once(function() handle:Disconnect() end)
end
