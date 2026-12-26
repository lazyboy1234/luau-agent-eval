--!strict
return function(object: Instance)
    task.spawn(function()
        while object.Parent do
            task.wait(1)
            if not object.Parent then break end
            object:SetAttribute("Pulse", (object:GetAttribute("Pulse") or 0) + 1)
        end
    end)
end
