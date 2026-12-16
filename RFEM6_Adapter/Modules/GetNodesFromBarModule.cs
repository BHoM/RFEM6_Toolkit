/*
 * This file is part of the Buildings and Habitats object Model (BHoM)
 * Copyright (c) 2015 - 2027, the respective contributors. All rights reserved.
 *
 * Each contributor holds copyright over their respective contributions.
 * The project versioning (Git) records all such contribution source information.
 *
 *
 * The BHoM is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Lesser General Public License as published by
 * the Free Software Foundation, either version 3.0 of the License, or
 * (at your option) any later version.
 *
 * The BHoM is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
 * GNU Lesser General Public License for more details.
 *
 * You should have received a copy of the GNU Lesser General Public License
 * along with this code. If not, see <https://www.gnu.org/licenses/lgpl-3.0.html>.
 */

using System.Collections.Generic;
using System.ComponentModel;
using System.Linq;

using BH.Engine.Base;
using BH.oM.Adapter;
using BH.oM.Adapters.RFEM6.Fragments;
using BH.oM.Structure.Elements;

namespace BH.Adapter.RFEM6
{
    [Description("Dependency module for fetching the nodes a bar keeps in its RFEMMemberData: nodes on the member and the rotation help node. " +
        "Pushed with the other nodes, the node comparer merges them with bar ends at the same position.")]
    public class GetNodesFromBarModule : IGetDependencyModule<Bar, Node>
    {
        public IEnumerable<Node> GetDependencies(IEnumerable<Bar> objects)
        {
            List<Node> nodes = new List<Node>();
            foreach (Bar bar in objects)
            {
                RFEMMemberData memberData = bar?.FindFragment<RFEMMemberData>();
                if (memberData == null)
                    continue;

                if (memberData.RotationHelpNode != null)
                    nodes.Add(memberData.RotationHelpNode);
                if (memberData.NodesOnMember != null)
                    nodes.AddRange(memberData.NodesOnMember.Where(node => node != null));
            }
            return nodes;
        }
    }
}

