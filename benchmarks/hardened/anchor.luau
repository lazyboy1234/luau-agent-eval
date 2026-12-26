--!strict
return function(value: unknown)
    if typeof(value) == "Instance" and value:IsA("BasePart") then
        value.Anchored = true
    end
end
