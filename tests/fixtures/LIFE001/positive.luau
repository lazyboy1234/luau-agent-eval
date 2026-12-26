--!strict
return function(player: Player)
    game:GetService("RunService").Heartbeat:Connect(function()
        print(player.Name)
    end)
end
